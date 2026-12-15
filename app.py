import base64
import glob
import io
import os
import sys

from antlr4 import InputStream
from flask import Flask, jsonify, request, send_from_directory

RAIZ = os.path.dirname(os.path.abspath(__file__))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import bazilio  # noqa: E402

app = Flask(__name__, static_folder="static", static_url_path="/static")


def ejecutar_codigo(codigo, entrada=""):
    salida_lineas = []
    flujo_entrada = io.StringIO(entrada or "")
    try:
        arbol = bazilio.parsear(InputStream(codigo))
        interprete = bazilio.Interprete(
            entrada=flujo_entrada,
            salida=lambda txt: salida_lineas.append(str(txt)),
        )
        interprete.cargar(arbol)
        interprete.ejecutar("Main")

        canales_serializados = []
        for num, datos in sorted(interprete.canales.items()):
            eventos_out = []
            for ev in datos["eventos"]:
                eventos_out.append({
                    "nota": ev["nota"],
                    "midi": bazilio.a_midi_num(ev["nota"]),
                    "inicio": ev["inicio"],
                    "dur": ev["dur"],
                })
            canales_serializados.append({
                "canal": num,
                "clave": datos["clave"],
                "instrumento": datos["instrumento"],
                "eventos": eventos_out,
            })

        return {
            "ok": True,
            "salida": salida_lineas,
            "tempo": interprete.tempo,
            "canales": canales_serializados,
        }
    except bazilio.ErrorBazilio as e:
        return {
            "ok": False,
            "error": str(e),
            "salida": salida_lineas,
            "tempo": 120,
            "canales": [],
        }


@app.get("/")
def raiz():
    return send_from_directory(os.path.join(RAIZ, "static"), "index.html")


@app.get("/salud")
def salud():
    return jsonify({"estado": "ok", "version": "1.0"})


@app.get("/api/ejemplos")
def ejemplos():
    lista = []
    for ruta in sorted(glob.glob(os.path.join(RAIZ, "ejemplos", "*.bzl"))):
        with open(ruta, encoding="utf-8") as f:
            lista.append({
                "nombre": os.path.splitext(os.path.basename(ruta))[0],
                "codigo": f.read(),
            })
    return jsonify(lista)


@app.post("/api/ejecutar")
def api_ejecutar():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict) or not isinstance(datos.get("codigo"), str):
        return jsonify({"ok": False, "error": "Envía un JSON con el campo «codigo»."}), 400

    res = ejecutar_codigo(datos["codigo"], entrada=datos.get("entrada", ""))
    canales_map = {
        c["canal"]: {
            "clave": c["clave"],
            "instrumento": c["instrumento"],
            "tiempo": max((e["inicio"] + e["dur"] for e in c["eventos"]), default=0),
            "eventos": [
                {"nota": e["nota"], "inicio": e["inicio"], "dur": e["dur"]}
                for e in c["eventos"]
            ],
        }
        for c in res.get("canales", [])
    }

    if canales_map:
        res["lilypond"] = bazilio.texto_lilypond(canales_map, tempo=res["tempo"])
        res["midi_b64"] = base64.b64encode(
            bazilio.bytes_midi(canales_map, tempo=res["tempo"])
        ).decode("ascii")
    else:
        res["lilypond"] = ""
        res["midi_b64"] = ""

    return jsonify(res), 200

if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=puerto, debug=True)