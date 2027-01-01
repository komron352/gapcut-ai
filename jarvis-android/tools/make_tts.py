"""python make_tts.py model.onnx tokens.txt folder: makes the voice fast enough for a phone.

The model is cut in two. tts_front.onnx turns letters into frames (light). tts_back.onnx turns frames into sound (heavy), so the
app can run it piece by piece and start speaking at once. The heavy half is int8, except its last stage, where int8 is audible.
"""
import os
import sys
import tempfile

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper
from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static
from onnxruntime.quantization.shape_inference import quant_pre_process

FRAMES = "/Mul_7_output_0"
TEXTS = ("салом ман ҷарвис ҳастам чӣ ёрӣ расонам", "имрӯз дар душанбе ҳаво офтобӣ аст ва шамол нест",
         "пойтахти тоҷикистон шаҳри душанбе мебошад", "нархи гӯшт дар бозор шаст сомонӣ шудааст", "ғояи хуб қабул шуд фардо оғоз мекунем")


def cut(model, start, end):
    """The part of the graph between the given tensors."""
    graph = model.graph
    maker = {name: k for k, node in enumerate(graph.node) for name in node.output}
    names, need, stack = set(), set(), [end]
    while stack:
        name = stack.pop()
        if name in names:
            continue
        names.add(name)
        k = maker.get(name)
        if name == start or k is None or k in need:
            continue
        need.add(k)
        node = graph.node[k]
        stack += [i for i in node.input if i]
        for attribute in node.attribute:
            if attribute.type == onnx.AttributeProto.GRAPH:
                stack += [i for inner in attribute.g.node for i in inner.input if i]
    frames = helper.make_tensor_value_info(FRAMES, TensorProto.FLOAT, ["N", 192, "T"])
    part = helper.make_graph([n for k, n in enumerate(graph.node) if k in need], "tts",
                             [frames] if start else list(graph.input), [frames] if end == FRAMES else [o for o in graph.output if o.name == end],
                             [i for i in graph.initializer if i.name in names])
    result = helper.make_model(part, opset_imports=model.opset_import)
    result.ir_version = 8
    return result


def half(model):
    """Weights as float16, cast back when the model loads: half the size, the same sound."""
    graph, casts = model.graph, []
    for item in list(graph.initializer):
        if item.data_type != TensorProto.FLOAT:
            continue
        data = numpy_helper.to_array(item)
        if data.size < 1024 or np.abs(data).max() > 60000:
            continue
        graph.initializer.remove(item)
        graph.initializer.append(numpy_helper.from_array(data.astype(np.float16), item.name + "_f16"))
        casts.append(helper.make_node("Cast", [item.name + "_f16"], [item.name], to=TensorProto.FLOAT, name="cast_" + item.name))
    nodes = casts + list(graph.node)
    del graph.node[:]
    graph.node.extend(nodes)
    return model


class Samples(CalibrationDataReader):
    def __init__(self, frames):
        self.items = iter([{FRAMES: f} for f in frames])

    def get_next(self):
        return next(self.items, None)


source, tokens, folder = sys.argv[1:]
model = onnx.load(source)
with open(tokens, encoding="utf-8") as file:
    ids = {line[0]: int(line[2:]) for line in file.read().split("\n") if len(line) > 2}
with tempfile.TemporaryDirectory() as temp:
    paths = [os.path.join(temp, name) for name in ("front.onnx", "back.onnx", "clean.onnx")]
    onnx.save(cut(model, None, FRAMES), paths[0])
    onnx.save(cut(model, FRAMES, "y"), paths[1])
    session, frames = ort.InferenceSession(paths[0]), []
    for text in TEXTS:
        x = np.array([[0] + [i for c in text for i in (ids[c], 0)]])
        frames.append(session.run(None, {"x": x, "x_length": np.array([x.shape[1]]), **{
            name: np.array([value], np.float32) for name, value in (("noise_scale", .667), ("length_scale", 1), ("noise_scale_w", .8))}})[0])
    quant_pre_process(paths[1], paths[2], skip_symbolic_shape=True)
    keep = [n.name for n in onnx.load(paths[2]).graph.node
            if any(part in n.name for part in ("conv_pre", "conv_post", "resblocks.9/", "resblocks.10/", "resblocks.11/"))]
    quantize_static(paths[2], os.path.join(folder, "tts_back.onnx"), Samples(frames), quant_format=QuantFormat.QDQ,
                    op_types_to_quantize=["Conv"], per_channel=True, activation_type=QuantType.QInt8, weight_type=QuantType.QInt8,
                    nodes_to_exclude=keep)
    onnx.save(half(onnx.load(paths[0])), os.path.join(folder, "tts_front.onnx"))
