"""python shrink_tts.py in.onnx out.onnx: keeps the weights as float16 (half the size) and casts them back on load."""
import sys

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

model = onnx.load(sys.argv[1])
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
onnx.save(model, sys.argv[2])
