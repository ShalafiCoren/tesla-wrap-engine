# Car templates

This folder holds one template per car: a 1024 × 1024 PNG with the flat layout of the
car panels. The engine uses it as the silhouette of the wrap.

Only `plantilla_demo.png` comes with this project. It is an invented car made by
`crea_demo.py` for the tests and the example.

The templates of the real cars do not come with this project. Tesla publishes them in
its repository: <https://github.com/teslamotors/custom-wraps>. That repository did not
state a license for the images when this project was prepared, so they are not copied
here. Download the template of your car yourself and check the terms there.

Save it in this folder with the name the engine expects:

| model id | car | file name |
|---|---|---|
| `model3` | Model 3 (before the 2024 update) | `plantilla_model3.png` |
| `model3_2024_sp` | Model 3 2024+ Standard and Premium | `plantilla_model3_2024_sp.png` |
| `model3_2024_perf` | Model 3 2024+ Performance | `plantilla_model3_2024_perf.png` |

Then make its panel map:

    python zonas.py --modelo model3_2024_sp

`zonas.py` names each panel by its position and size. If the template does not match
the panel table of that model, it stops and writes nothing.

The silhouette comes from the alpha channel if the PNG has one, and from the brightness
if it does not (white = paint).
