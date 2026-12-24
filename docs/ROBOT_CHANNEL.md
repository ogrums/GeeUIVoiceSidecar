# Canal robot `GET /robot`

WebSocket sur le **même port** que le sidecar (`ws://<hôte>:13306/robot`).
Pas de broker MQTT, pas de second port à ouvrir dans Docker.

Le robot garde la sécurité (confirmation « Je peux y aller ? », refus en charge).
Le serveur ne fait qu'envoyer une commande déjà validée.

## Messages

Serveur → robot

```json
{"type":"command","id":"c1","action":"expression","code":"h0006"}
{"type":"command","id":"c2","action":"motor","cmd":"forward","duration_ms":800,"needs_confirm":true}
{"type":"command","id":"c3","action":"light","color":"purple","on":true}
{"type":"command","id":"c4","action":"antenna","angle":45}
{"type":"command","id":"c5","action":"display","text":"Hermes"}
{"type":"command","id":"c6","action":"photo"}
{"type":"command","id":"c7","action":"volume","cmd":"up"}
{"type":"speak","text":"Je réfléchis…","emotion":"neutral"}
```

Robot → serveur

```json
{"type":"ack","id":"c2","ok":true}
{"type":"ack","id":"c2","ok":false,"error":"en charge"}
{"type":"status","battery":87,"charging":false,"face":"h0059","motor_ready":true}
{"type":"event","name":"cliff","value":true}
```

`needs_confirm` vaut vrai pour `forward`, `back` et `home`. Un ack `ok: true` veut dire « reçu », pas « le robot a déjà bougé ».

Jeton optionnel : `ROBOT_WS_TOKEN`. Le robot l'envoie dans `X-Robot-Token` (ou `?token=`).

Les balises déjà utilisées par l'app (`[move:forward]`, `[light:purple]`, `[photo]`, …) peuvent être repoussées sur le socket avec `hub.relay_tags(texte)`.

## Branchement

- Sidecar : `robot_channel.maybe_upgrade` est appelé au début de `Handler._get`.
- App : [client/kotlin/RobotChannel.kt](../client/kotlin/RobotChannel.kt) se copie dans `voice-core` (`com.geeui.voice.bus`). OkHttp garde le socket et appelle `interpretFrame` / `applyOrder`.

## Cahier de test

Exécuté par `python -m unittest test_robot_channel.py`.

| # | Cas | Attendu |
|---|---|---|
| 1 | Clé RFC 6455 `dGhlIHNhbXBsZSBub25jZQ==` | Accept `s3pPLMBiTxaQ9kYGzzhZRbK+xOo=` |
| 2 | `expression` `H0006` | code normalisé `h0006` |
| 3 | `motor forward` | `needs_confirm: true`, `stop` sans confirmation |
| 4 | action `reboot`, visage invalide, durée 99999, couleur `pink`, angle 200, émotion inconnue | `ProtocolError`, rien n'est envoyé |
| 5 | ack / status / event valides | copie réduite acceptée |
| 6 | status batterie 140, type `command` venant du robot, JSON qui n'est pas un objet | refusé |
| 7 | texte `[move:forward] [light:purple] [photo]` | trois commandes ; `[move:sideways]` ignoré |
| 8 | frame client masquée, frame serveur non masquée | aller-retour OK ; une frame texte client sans masque est refusée |
| 9 | handshake réel + `expression` | 101, le robot reçoit le JSON, la frame serveur n'est pas masquée |
| 10 | ack + status + ping | hub mémorise l'ack et la batterie 87, pong renvoyé |
| 11 | deux robots connectés + `speak` | les deux reçoivent le même texte |
| 12 | JSON `{` puis un event `touch` | frame `error`, la connexion reste ouverte, l'event est enregistré |
| 13 | `ROBOT_WS_TOKEN=secret` | sans jeton : 401 ; avec `X-Robot-Token: secret` : 101 |
| 14 | `GET /robot` sans `Upgrade` | 426 |
| 15 | `relay_tags("[move:forward]")` | le robot reçoit `action: motor`, `needs_confirm: true` |

Côté Kotlin (non exécuté ici, pas de JDK Android dans cet environnement) : `interpretFrame` + `applyOrder` sur un `RecordingBus`.

- `expression h0006` → `showFace("h0006")`, ack ok
- `motor forward` + `needs_confirm` → pas de `controlMotion`, callback de confirmation, ack ok
- `motor forward` pendant la charge → ack `ok: false`, erreur `en charge`
- `light purple` → `antennaLight(true, 7)`
- action inconnue → ack `ok: false`, le bus ne bouge pas
