"""The pipeline skips current steps and reruns those whose input changed."""
import pytest

from reservoir_forecast import pipeline as p


@pytest.fixture
def steps(tmp_path, monkeypatch):
    source, middle, final = (tmp_path / n for n in ("source", "middle", "final"))
    source.write_text("1")
    calls = []

    class FakeStep(p.Step):
        def run(self):
            calls.append(self.name)
            self.outputs[0].write_text(self.inputs[0].read_text() + self.name)

    monkeypatch.setattr(p, "STATE", tmp_path / "state" / "state.json")
    monkeypatch.setattr(p, "STEPS", [FakeStep("a", "config", (source,), (middle,)),
                                     FakeStep("b", "config", (middle,), (final,))])
    return source, final, calls


def test_only_changed_steps_run(steps):
    source, final, calls = steps
    p.run()
    p.run()
    assert calls == ["a", "b"]
    source.write_text("2")
    p.run()
    assert calls == ["a", "b", "a", "b"] and final.read_text() == "2ab"


def test_missing_output_and_force(steps):
    _, final, calls = steps
    p.run()
    final.unlink()
    p.run()
    assert calls == ["a", "b", "b"]
    p.run(force=True)
    assert calls == ["a", "b", "b", "a", "b"]


def test_every_input_is_raw_or_written_by_an_earlier_step():
    written = set(p.RAW_IBB)
    for step in p.STEPS:
        assert set(step.inputs) <= written, step.name
        written |= set(step.outputs)
