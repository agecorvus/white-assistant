"""Pruebas del satélite sin micrófono, altavoz ni cerebro (biblioteca estándar)."""

import io
import sys
import unittest
import wave
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if (HERE.parent.parent / "apps").is_dir():   # en el repo; en la imagen van copiados al lado
    sys.path.insert(0, str(HERE.parent.parent / "apps" / "desktop"))

import satellite  # noqa: E402


class BrainFake:
    def __init__(self, ear, answer=None):
        self.ear, self.answer = ear, answer or {"text": "Fact.", "pending_items": []}
        self.messages = []

    def hear(self, audio):
        return self.ear

    def message(self, text):
        self.messages.append(text)
        return self.answer

    def voice(self, text):
        return text.encode()


class Tests(unittest.TestCase):
    def create(self, ear, simulate=False, answer=None):
        self.played = []
        self.brain = BrainFake(ear, answer)
        return satellite.Satellite(self.brain, self.played.append, simulate, clock=lambda: 100.0)

    def test_without_its_name_it_does_nothing(self):
        s = self.create("pon la tele")
        self.assertIsNone(s.attend(b""))
        self.assertEqual((self.brain.messages, self.played), ([], []))

    def test_command_with_its_name(self):
        s = self.create("White, qué hora es")
        self.assertEqual(s.attend(b""), "que hora es")
        self.assertEqual(self.brain.messages, ["que hora es"])
        self.assertEqual(self.played, [b"Fact."])

    def test_only_the_name_opens_conversation(self):
        s = self.create("White.")
        s.attend(b"")
        self.assertEqual(self.played, [])   # no habla por hablar
        self.brain.ear = "enciende el taller"
        self.assertEqual(s.attend(b""), "enciende el taller")

    def test_simulation_does_not_send_commands(self):
        s = self.create("White apaga el pihole", simulate=True)
        s.attend(b"")
        self.assertEqual(self.brain.messages, [])
        self.assertIn("Simulación".encode(), self.played[0])

    def test_with_several_pending_the_yes_needs_the_name(self):
        s = self.create("White apaga el pihole", answer={"text": "¿Confirmas?", "pending_items": [3]})
        s.attend(b"")
        self.brain.ear = "sí"
        self.assertIsNone(s.attend(b""))
        self.brain.ear = "White, sí"
        self.assertEqual(s.attend(b""), "yes")

    def test_power_and_wav(self):
        self.assertEqual(satellite.power(bytes(960)), 0.0)
        strong = array("h", [16384] * 480).tobytes()
        self.assertAlmostEqual(satellite.power(strong), 0.5)
        with wave.open(io.BytesIO(satellite.a_wav([strong, strong]))) as w:
            self.assertEqual((w.getframerate(), w.getnframes()), (16000, 960))



class ForVoiceTest(unittest.TestCase):
    def test_removes_urls_e_ips(self):
        t = satellite.for_voice("Abierto en http://192.168.1.10:8700/panel/ en el monitor 2.")
        self.assertNotIn("192", t)
        self.assertNotIn("http", t)
        self.assertEqual(satellite.for_voice("Escucha en 10.0.0.5:8700."), "Escucha en.")

    def test_leaves_normal_phrases_alone(self):
        self.assertEqual(satellite.for_voice("Cámara encendida."), "Cámara encendida.")

class HushTest(unittest.TestCase):
    def test_is_silent(self):
        for t in ["cállate", "Hushes", "para ya", "silencio por favor", "enough", "stop"]:
            self.assertTrue(satellite.is_silent(t), t)
        for t in ["que hora es", "para qué sirve esto", "abre el panel"]:
            self.assertFalse(satellite.is_silent(t), t)

    def test_silence_with_name_and_repeated(self):
        for t in ["White, cállate", "cállate white", "para, para", "calla ya", "vale, ya está",
                  "cállate un momento", "wait"]:
            self.assertTrue(satellite.is_silent(t), t)
        for t in ["para el panel", "espera a ver qué hora es", "white abre el panel"]:
            self.assertFalse(satellite.is_silent(t), t)

    def test_short_shut_up_does_not_call_the_brain(self):
        cuts = []
        cer = BrainFake("white cállate")
        sat = satellite.Satellite(cer, lambda w: None, False, clock=lambda: 100.0,
                                stop=lambda: cuts.append(1))
        sat.attend(b"x", 100.0, True)
        self.assertEqual(cuts, [1])
        self.assertEqual(cer.messages, [])

    def test_answer_is_discarded_if_interrupted(self):
        played = []
        cer = BrainFake("white que hora es")
        sat = satellite.Satellite(cer, played.append, False, clock=lambda: 100.0,
                                discard=lambda: True)
        sat.attend(b"x", 100.0, True)
        self.assertEqual(played, [])


class EcoTest(unittest.TestCase):
    def test_eco_own(self):
        self.assertTrue(satellite.is_echo("he abierto el panel tres", ["Panel abierto, he abierto el panel tres"]))

    def test_voice_of_age_no_is_echo(self):
        self.assertFalse(satellite.is_echo("white enciende la cámara", ["he abierto el panel"]))


if __name__ == "__main__":
    unittest.main()


class TestGeneration(unittest.TestCase):
    def test_cut_discards_voice_in_synthesis(self):
        said = []
        class C:
            def voice(self, t):
                sat.cut()          # «cállate» llega mientras se sintetiza
                return b"x"
        sat = satellite.Satellite(C(), said.append, simulate=False)
        sat.say("hola que tal")
        self.assertEqual(said, [])

    def test_without_cut_sounds(self):
        said = []
        class C:
            def voice(self, t):
                return b"x"
        sat = satellite.Satellite(C(), said.append, simulate=False)
        sat.say("hola que tal")
        self.assertEqual(said, [b"x"])
