/**
 * Robot side of the sidecar WebSocket (`ws://<host>:13306/robot`).
 *
 * Drop this file into GeeUIVoice `voice-core` (`com.geeui.voice.bus`).
 * The Android service owns the socket (OkHttp). This class only decides what a
 * message means and which [RobotBus] call to make. Movement that needs a
 * confirmation is not executed here: [onConfirm] is called instead, the same
 * rule as [com.geeui.voice.session.ActionTags].
 *
 * No Android or org.json import, so the mapping can be unit-tested on the JDK.
 */
package com.geeui.voice.bus

/** One command the sidecar asked for. `fields` holds only the extra keys (code, cmd, …). */
data class RobotOrder(
    val id: String,
    val action: String,
    val fields: Map<String, String>,
    val needsConfirm: Boolean,
)

/** What the app should do with one frame: an optional ack to send back, and an optional line to speak. */
data class RobotFrame(
    val ack: Map<String, Any?>?,
    val speak: String?,
    val emotion: String?,
    val order: RobotOrder?,
)

/**
 * Reads one JSON object already parsed to a map (OkHttp does the socket, the
 * activity parses the JSON). Returns what to ack and what to run.
 */
fun interpretFrame(message: Map<String, Any?>): RobotFrame {
    return when (message["type"] as? String) {
        "speak" -> RobotFrame(
            ack = null,
            speak = message["text"] as? String,
            emotion = (message["emotion"] as? String) ?: "neutral",
            order = null,
        )
        "command" -> {
            val id = message["id"] as? String
            val action = (message["action"] as? String)?.lowercase()
            if (id.isNullOrBlank() || action.isNullOrBlank() || action !in KNOWN_ACTIONS) {
                return RobotFrame(ack(id, false, "action inconnue"), null, null, null)
            }
            val fields = linkedMapOf<String, String>()
            for (key in listOf("code", "cmd", "color")) {
                val value = message[key] as? String ?: continue
                fields[key] = value.lowercase()
            }
            val shown = message["text"] as? String
            if (!shown.isNullOrEmpty()) fields["text"] = shown
            for (key in listOf("duration_ms", "angle")) {
                val value = message[key]
                if (value is Number) fields[key] = value.toInt().toString()
            }
            if (message["on"] == false) fields["on"] = "false"
            val confirm = message["needs_confirm"] == true ||
                (action == "motor" && fields["cmd"] in CONFIRM)
            RobotFrame(null, null, null, RobotOrder(id, action, fields, confirm))
        }
        else -> RobotFrame(ack(null, false, "type inconnu"), null, null, null)
    }
}

/**
 * Runs an order on the bus. A movement that needs confirmation is not started:
 * [onConfirm] receives it and the ack says the order was accepted, not that the
 * robot already moved. While [charging] is true, walk and go-home are refused.
 */
fun applyOrder(
    bus: RobotBus,
    order: RobotOrder,
    charging: Boolean = false,
    onConfirm: (RobotOrder) -> Unit = {},
): Map<String, Any?> {
    if (order.needsConfirm) {
        if (charging && order.fields["cmd"] != "stop") {
            return ack(order.id, false, "en charge")
        }
        onConfirm(order)
        return ack(order.id, true)
    }
    val ok = run(bus, order)
    return if (ok) ack(order.id, true) else ack(order.id, false, "action refusée")
}

/** Really runs an order that is allowed to happen now. */
fun run(bus: RobotBus, order: RobotOrder): Boolean {
    return when (order.action) {
        "expression" -> {
            val code = order.fields["code"]
            val params = order.fields["params"]
            val hasCode = code != null && FACE.matches(code)
            val hasParams = !params.isNullOrBlank()
            if (!hasCode && !hasParams) false
            else {
                if (hasCode) bus.showFace(code!!)
                if (hasParams) bus.showFaceParams(params!!)
                true
            }
        }
        "motor" -> when (val cmd = order.fields["cmd"]) {
            "forward", "back", "stop" -> {
                bus.controlMotion(MOTOR.getValue(cmd), 1, 3)
                true
            }
            "home" -> {
                bus.speechCmd("goHome", "")
                true
            }
            else -> false
        }
        "light" -> {
            if (order.fields["on"] == "false") {
                bus.antennaLight(false, 0)
                true
            } else {
                val color = lightId(order.fields["color"]?.uppercase())
                if (color == null) false
                else {
                    bus.antennaLight(true, color)
                    true
                }
            }
        }
        "antenna" -> {
            val angle = order.fields["angle"]?.toIntOrNull()
            if (angle == null || angle !in 0..180) false
            else {
                bus.ears(3, 1, 400, angle)
                true
            }
        }
        "display" -> {
            val text = order.fields["text"]
            if (text.isNullOrBlank()) false
            else {
                bus.speechCmd("display", text)
                true
            }
        }
        "photo" -> {
            bus.speechCmd("takePhoto", "")
            true
        }
        "volume" -> when (order.fields["cmd"]) {
            "up" -> {
                bus.speechCmd("volumeUp", "")
                true
            }
            "down" -> {
                bus.speechCmd("volumeDown", "")
                true
            }
            else -> false
        }
        else -> false
    }
}

/** JSON-ready ack object. The socket layer serializes it as one text frame. */
fun ack(id: String?, ok: Boolean, error: String? = null): Map<String, Any?> {
    val out = linkedMapOf<String, Any?>("type" to "ack", "id" to (id ?: ""), "ok" to ok)
    if (!error.isNullOrBlank()) out["error"] = error
    return out
}

private val KNOWN_ACTIONS = setOf("expression", "motor", "light", "antenna", "display", "photo", "volume")
private val CONFIRM = setOf("forward", "back", "home")
private val MOTOR = mapOf("forward" to 98, "back" to 64, "stop" to 0)
private val FACE = Regex("h\\d{4}")
