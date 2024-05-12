"""Build a small variable-length masked RMS graph. No downloaded weights."""

from onnx import TensorProto, checker, helper


def model_bytes() -> bytes:
    values = helper.make_tensor_value_info("values", TensorProto.FLOAT, ["N", "W"])
    mask = helper.make_tensor_value_info("mask", TensorProto.FLOAT, ["N", "W"])
    score = helper.make_tensor_value_info("score", TensorProto.FLOAT, ["N"])
    axes = helper.make_tensor("axes", TensorProto.INT64, [1], [1])
    nodes = [
        helper.make_node("Mul", ["values", "values"], ["square"]),
        helper.make_node("Mul", ["square", "mask"], ["masked"]),
        helper.make_node("ReduceSum", ["masked", "axes"], ["sum"], keepdims=0),
        helper.make_node("ReduceSum", ["mask", "axes"], ["length"], keepdims=0),
        helper.make_node("Div", ["sum", "length"], ["mean"]),
        helper.make_node("Sqrt", ["mean"], ["score"]),
    ]
    graph = helper.make_graph(nodes, "masked_rms", [values, mask], [score], [axes])
    model = helper.make_model(
        graph, producer_name="batch-lane", opset_imports=[helper.make_opsetid("", 13)], ir_version=8
    )
    checker.check_model(model)
    return model.SerializeToString()
