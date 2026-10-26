import io

import pytest

from ftpless.ui import UI


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    d = tmp_path / "cfg"
    monkeypatch.setenv("FTPLESS_CONFIG_DIR", str(d))
    return d


class ScriptedInput:
    def __init__(self, answers, out):
        self.answers = list(answers)
        self.out = out
        self.prompts = []

    def __call__(self, prompt=""):
        self.out.write(prompt)
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        ans = self.answers.pop(0)
        self.out.write(ans + "\n")
        return ans


@pytest.fixture
def make_ui():
    def factory(answers):
        out = io.StringIO()
        inp = ScriptedInput(answers, out)
        return UI(plain=True, input_func=inp, out=out), out, inp

    return factory
