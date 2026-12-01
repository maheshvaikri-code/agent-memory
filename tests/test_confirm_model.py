import subprocess
import sys

import pytest

from agent_memory.retrieval.confirm import MODEL_NAME, CrossEncoderConfirmer


def test_importing_the_confirm_module_imports_no_model_library():
    import os
    from pathlib import Path
    src = str(Path(__file__).resolve().parent.parent / "src")
    code = (
        "import sys\n"
        "import agent_memory.retrieval.confirm\n"
        # `import agent_memory` already loads the confirm module, so a before/after diff of
        # sys.modules would hide a model import made at its top level: check everything loaded.
        "assert 'agent_memory.retrieval.confirm' in sys.modules\n"
        "bad = sorted({m.split('.')[0] for m in sys.modules} & {'sentence_transformers', 'torch', 'transformers'})\n"
        "print(bad)\n"
        "raise SystemExit(1 if bad else 0)\n"
    )
    # `-I` ignores PYTHONPATH and the editable install here points elsewhere, so the clean
    # interpreter gets the source tree through PYTHONPATH instead.
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          cwd=".", env={**os.environ, "PYTHONPATH": src})
    assert done.returncode == 0, done.stdout + done.stderr


def test_constructing_the_confirmer_loads_nothing():
    confirmer = CrossEncoderConfirmer()
    assert confirmer._model is None and confirmer.model_name == MODEL_NAME


@pytest.fixture(scope="module")
def loaded(request):
    import contextlib
    import os
    # torch, transformers and huggingface_hub attach logging handlers to whatever sys.stderr is
    # when they are first imported. Under pytest's capture that is a stream closed after this
    # module, which later crashes unrelated tests, so the first import happens with capture off.
    capture = request.config.pluginmanager.getplugin("capturemanager")
    with (capture.global_and_fixture_disabled() if capture else contextlib.nullcontext()):
        pytest.importorskip("sentence_transformers")
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        confirmer = CrossEncoderConfirmer()
        try:
            confirmer._load()
        except Exception as exc:      # only a failure to LOAD the model (not in the local cache) skips
            pytest.skip(f"model not available offline: {exc}")
        confirmer.scores("warm up", ["x"])      # outside the try: a real _predict bug must fail, not skip
    return confirmer


def test_a_relevant_text_scores_above_an_unrelated_one(loaded):
    task = "cap the retries of the webhook sender"
    relevant, unrelated = ("webhook delivery retries are capped at five attempts",
                           "the cafeteria menu changes on Mondays")
    a, b = loaded.scores(task, [relevant, unrelated])
    assert a > b


def test_scores_are_raw_logits_not_probabilities(loaded):
    scores = loaded.scores("cap the retries of the webhook sender",
                           ["the cafeteria menu changes on Mondays", "webhook retries capped at five"])
    assert min(scores) < 0 or max(scores) > 1, scores     # a sigmoid would keep both inside (0, 1)


def test_an_empty_list_scores_to_an_empty_list(loaded):
    assert loaded.scores("task", []) == []
