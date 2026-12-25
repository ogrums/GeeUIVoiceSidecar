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

## Simulateur

Ouvrir `http://<hôte>:13306/robot/sim` pendant que le sidecar tourne.

La page se connecte comme le robot (`ws://<hôte>/robot`). L'écran est le shader **RuxFace** (dépôt `ogrums/RuxFace`, table `hNNNN`). Le corps reprend la silhouette du RUX (tête ronde, oreilles latérales, jambes, semelles rouges). Ce n'est pas un scan, et three.js n'y changerait rien sans un fichier glTF : il apporterait surtout un chargeur de modèle, des ombres et un graphe de scène. La lumière `antenna` allume le bandeau des oreilles. Les oreilles tournent avec `antenna` (repos à 15°). Les jambes plient sur `forward` / `back` pendant `duration_ms` (1,2 s si la durée est absente). `stop` fige la marche. `home` arrête les jambes et fait pivoter le corps d'un tour. `photo` est un flash blanc.

Le panneau « Micro, caméra, cerveau » appelle les mêmes routes que l'application :

- `POST /v1/audio/transcriptions` (WAV 16 kHz) puis l'émotion renvoyée
- `POST /hermes/intent` (et `POST /hermes/tasks` seulement si la case est cochée)
- `POST /v1/chat/completions` avec `stream: false`, ou une photo `image_url` en JPEG
- `POST /v1/audio/speech` si « lire la réponse » est coché

Le journal préfixe `api` ces appels (statut, durée, en-tête `X-Chat-Route` : `nanobot`, `lemonade`, `lemonade-vision` ou `local`) et `bus` ce que le robot exécute. Les balises `[move:forward]`, `[light:purple]`, `[photo]`, … de la réponse sont renvoyées sur le WebSocket, avec la même confirmation que les boutons.

Les fichiers `/robot/face.js` et `/robot/body.js` sont servis par le même port. Pas de CDN.

Les déplacements `forward`, `back` et `home` demandent « Je peux y aller ? ». En charge, ils sont refusés. Les boutons de droite font `POST /robot/command` et `POST /robot/speak`. Le sidecar renvoie la commande sur le WebSocket, donc le panneau de gauche la reçoit comme le vrai robot. `delivered` vaut le nombre de robots connectés.

Une action inconnue répond 400 et n'est pas envoyée. Si `ROBOT_WS_TOKEN` est défini, la page et ces POST doivent envoyer le même jeton.

## Branchement

- Sidecar : `robot_channel.maybe_upgrade` est appelé au début de `Handler._get`. `GET /robot/sim` sert le simulateur, `GET /robot/face.js` et `GET /robot/body.js` servent le visage et le corps, `POST /robot/command` et `POST /robot/speak` poussent une commande vers les robots connectés.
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
| 16 | `GET /robot/face.js` et `GET /robot/body.js` | 200 ; le shader (`gl_FragColor`, `RuxFace`) et le corps (`RuxBody`, oreilles) |

Côté Kotlin (non exécuté ici, pas de JDK Android dans cet environnement) : `interpretFrame` + `applyOrder` sur un `RecordingBus`.

- `expression h0006` → `showFace("h0006")`, ack ok
- `motor forward` + `needs_confirm` → pas de `controlMotion`, callback de confirmation, ack ok
- `motor forward` pendant la charge → ack `ok: false`, erreur `en charge`
- `light purple` → `antennaLight(true, 7)`
- action inconnue → ack `ok: false`, le bus ne bouge pas
