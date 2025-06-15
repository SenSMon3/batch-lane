import pytest

np = pytest.importorskip("numpy")
ort = pytest.importorskip("onnxruntime")
pytest.importorskip("onnx")

from lab.model import model_bytes  # noqa: E402


def test_generated_model_ignores_nonzero_padding_on_cpu():
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(model_bytes(), options, providers=["CPUExecutionProvider"])
    assert session.get_providers() == ["CPUExecutionProvider"]
    features = np.array([[3, 4, 99], [-7, 99, 99]], dtype=np.float32)
    mask = np.array([[1, 1, 0], [1, 0, 0]], dtype=np.float32)
    [scores] = session.run(["score"], {"values": features, "mask": mask})
    np.testing.assert_allclose(scores, [np.sqrt(12.5), 7.0])
    [short] = session.run(None, {"values": features[:, :1], "mask": mask[:, :1]})
    np.testing.assert_allclose(short, [3, 7])
