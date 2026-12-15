from http.server import HTTPServer, SimpleHTTPRequestHandler
import json
import os
import re
import shutil
import subprocess
import sys


def _nombre_seguro(nombre):
    base = os.path.splitext(nombre.strip())[0]
    limpio = re.sub(r"[^a-zA-Z0-9_-]+", "_", base).strip("_")
    return limpio or "prueba"


def _elegir_carpeta_nativa():
    """Abre un diálogo nativo del sistema para elegir una carpeta destino."""
    if shutil.which("zenity"):
        r = subprocess.run(
            ["zenity", "--file-selection", "--directory", "--title=Selecciona dónde guardar los archivos"],
            capture_output=True,
            text=True,
        )
        return r.stdout.strip() if r.returncode == 0 else None

    if shutil.which("kdialog"):
        r = subprocess.run(
            ["kdialog", "--getexistingdirectory", os.path.expanduser("~")],
            capture_output=True,
            text=True,
        )
        return r.stdout.strip() if r.returncode == 0 else None

    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        carpeta = filedialog.askdirectory(title="Selecciona dónde guardar los archivos")
        root.destroy()
        return carpeta or None
    except Exception:
        return ""


def _listar_resultados(raiz="resultados"):
    if not os.path.isdir(raiz):
        return []
    lista = []
    for nombre in sorted(os.listdir(raiz)):
        carpeta = os.path.join(raiz, nombre)
        if not os.path.isdir(carpeta):
            continue
        archivos = sorted(
            f for f in os.listdir(carpeta)
            if os.path.isfile(os.path.join(carpeta, f)) and not f.endswith(".zip")
        )
        if not archivos:
            continue
        bzl_txt, ly_txt = "", ""
        ruta_bzl = os.path.join(carpeta, f"{nombre}.bzl")
        ruta_ly = os.path.join(carpeta, f"{nombre}.ly")
        if os.path.exists(ruta_bzl):
            with open(ruta_bzl, "r", encoding="utf-8", errors="replace") as f:
                bzl_txt = f.read()
        if os.path.exists(ruta_ly):
            with open(ruta_ly, "r", encoding="utf-8", errors="replace") as f:
                ly_txt = f.read()

        lista.append({
            "nombre": nombre,
            "carpeta": f"resultados/{nombre}",
            "archivos": archivos,
            "codigo_bzl": bzl_txt,
            "codigo_ly": ly_txt,
        })
    return lista


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _responder_json(self, datos, status=200):
        cuerpo = json.dumps(datos).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path == "/api/resultados":
            self._responder_json({"pruebas": _listar_resultados()})
            return
        super().do_GET()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        if self.path == "/ejecutar":
            nombre = _nombre_seguro(data.get("archivo", "prueba"))
            codigo = data.get("codigo", "")
            if "Main |:" not in codigo:
                codigo = f"Main |:\n    (:) {{ {codigo} }}\n:|"

            carpeta = os.path.join("resultados", nombre)
            if os.path.exists(carpeta):
                shutil.rmtree(carpeta)
            os.makedirs(carpeta, exist_ok=True)

            ruta_bzl = os.path.join(carpeta, f"{nombre}.bzl")
            with open(ruta_bzl, "w", encoding="utf-8") as f:
                f.write(codigo)

            res = subprocess.run(
                [sys.executable, "bazilio.py", ruta_bzl],
                capture_output=True,
                text=True,
            )

            salida = res.stderr.strip() or res.stdout.strip()
            ok = res.returncode == 0
            zip_url = None

            if ok:
                shutil.make_archive(carpeta, "zip", carpeta)
                zip_url = f"/resultados/{nombre}.zip"

            self._responder_json({
                "ok": ok,
                "nombre": nombre,
                "resultado": salida or ("Compilado correctamente." if ok else "Error desconocido."),
                "zip_url": zip_url,
                "pruebas": _listar_resultados(),
            })
            return

        if self.path == "/api/guardar_en":
            nombre = _nombre_seguro(data.get("nombre", "prueba"))
            origen = os.path.join("resultados", nombre)
            if not os.path.isdir(origen):
                self._responder_json({"ok": False, "mensaje": "Primero compila la prueba antes de guardarla."})
                return

            destino_base = data.get("destino", "").strip() or _elegir_carpeta_nativa()
            if destino_base is None:
                self._responder_json({"ok": False, "cancelado": True, "mensaje": "Guardado cancelado."})
                return
            if destino_base == "":
                self._responder_json({
                    "ok": False,
                    "mensaje": "No se encontró selector gráfico (zenity/kdialog/tk). Usa 'Guardar .zip como...' o escribe la ruta."
                })
                return

            destino_final = os.path.join(os.path.expanduser(destino_base), nombre)
            os.makedirs(destino_final, exist_ok=True)
            copiados = []
            for archivo in sorted(os.listdir(origen)):
                ruta_src = os.path.join(origen, archivo)
                if os.path.isfile(ruta_src):
                    shutil.copy2(ruta_src, os.path.join(destino_final, archivo))
                    copiados.append(archivo)

            self._responder_json({
                "ok": True,
                "destino": destino_final,
                "archivos": copiados,
                "mensaje": f"Se guardaron {len(copiados)} archivos en: {destino_final}",
            })
            return


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"Servidor Bazilio corriendo en http://localhost:{port}")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()