---
name: voice-assistant
description: Voice activation, calm speech-to-text/text-to-speech, and background media pausing.
tools: [media.pause_all, volume.get, volume.set, volume.mute]
keywords: [voice, speak, talk, pause, pause video, pause audio, wake word, case ai, kartik]
---

# Voice Assistant

## When to Activate
Activate for voice conversations, wake-word handling, and audio/media control.

## Required Tools
`media.pause_all`, `volume.get`, `volume.set`, `volume.mute`

## Execution Instructions
1. Pause background media via media.pause_all when wake phrases are heard.
2. Wait calmly for the user to finish speaking (900ms pause).
3. Reply concisely at a relaxed pace (0.45 rate).

## Error Handling
On macOS without JS Apple Events enabled, fall back to native Music/Spotify/VLC pause.

## Verification
Confirm media.pause_all returns paused apps and voice playback buffers smoothly.

## Safety Restrictions
Mute mic during agent playback on half-duplex Live backends to prevent self-echo loops.
