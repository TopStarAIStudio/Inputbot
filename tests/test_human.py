import random
import unittest

from inputbot.core import human

SAMPLES = ["Hello, World! typo test 123 - ok?", "The quick brown fox jumps over the lazy dog.",
           "def f(x):\n    return x * 2\n", "ÄÖÜ äöü — naïve café", ""]


def replay(ops):
    out = []
    for op in ops:
        if op.kind == "char":
            out.append(op.ch)
        elif op.kind == "back":
            out.pop()
    return "".join(out)


class TypingPlanTests(unittest.TestCase):
    def test_plan_always_produces_the_text(self):
        # Profiles with fix_rate < 1 leave some typos in on purpose ("Sloppy & rushed").
        for name, prof in human.PRESETS.items():
            if prof.fix_rate < 1:
                continue
            for text in SAMPLES:
                for seed in range(60):
                    with self.subTest(profile=name, seed=seed, text=text[:12]):
                        ops = human.plan_typing(text, prof, random.Random(seed))
                        self.assertEqual(replay(ops), text)

    def test_sloppy_profile_timing_is_sane(self):
        prof = human.PRESETS["Sloppy & rushed"]
        for seed in range(60):
            ops = human.plan_typing(SAMPLES[1], prof, random.Random(seed))
            self.assertTrue(all(op.delay >= 0 and op.hold >= 0 for op in ops))

    def test_spintax_expansion(self):
        out = human.expand_text("{a|b} {rand:5-5}", random.Random(1))
        self.assertIn(out[0], "ab")
        self.assertTrue(out.endswith("5"))


if __name__ == "__main__":
    unittest.main()
