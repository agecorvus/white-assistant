# Voice

There are three ways to talk to White.

## In the panel

Press the 🔊 button or the `V` key. It is off by default. Hands-free listening in the browser needs HTTPS (see [mobile.md](mobile.md)) and recognises English.

## A satellite in another room

`agents/voice/satellite.py` uses a microphone and a speaker. It reacts only to phrases that mention "White", you can interrupt it while it talks, "stop" and "be quiet" are handled locally, and audio is not saved.

It only simulates until you set `VOICE_SIMULATE=0`. Calibrate the microphone first:

```bash
python3 agents/voice/satellite.py --level
```

In Docker, start it with the `voice` profile: `sudo docker compose --profile voice up -d`. Set `AUDIO_GID` to the group of `/dev/snd`.

Check the hardware with `scripts/hardware/check_microphone.sh --record` and `scripts/hardware/check_speaker.sh --play`.

## Speech engines

White can speak with ElevenLabs (paid, online), Kokoro or Piper (local). Piper is the fallback. Choose with `WHITE_VOICE_MOTOR`.
