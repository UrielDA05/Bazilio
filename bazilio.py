import os
import shutil
import subprocess
import sys
import threading
import unicodedata

from antlr4 import CommonTokenStream, FileStream
from antlr4.error.ErrorListener import ErrorListener

from BazilioLexer import BazilioLexer
from BazilioParser import BazilioParser
from BazilioVisitor import BazilioVisitor


class ErrorBazilio(Exception):
    """Error de sintaxis o de ejecución de un programa Bazilio."""


class _ListenerErrores(ErrorListener):
    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        raise ErrorBazilio(
            f"Error de sintaxis en la línea {line}, columna {column}: {msg}")


def parsear(flujo):
    lexer = BazilioLexer(flujo)
    lexer.removeErrorListeners()
    lexer.addErrorListener(_ListenerErrores())
    parser = BazilioParser(CommonTokenStream(lexer))
    parser.removeErrorListeners()
    parser.addErrorListener(_ListenerErrores())
    return parser.programa()


def _div_c(a, b):
    """División entera con truncamiento hacia cero, como en C."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


NOTA_MIN, NOTA_MAX = 0, 51
MAX_CANALES = 8
_POSICION = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}
_SEMITONOS_BLANCA = [0, 2, 4, 5, 7, 9, 11]

INSTRUMENTOS_GM = [
    "acoustic grand", "bright acoustic", "electric grand", "honky-tonk",
    "electric piano 1", "electric piano 2", "harpsichord", "clav",
    "celesta", "glockenspiel", "music box", "vibraphone",
    "marimba", "xylophone", "tubular bells", "dulcimer",
    "drawbar organ", "percussive organ", "rock organ", "church organ",
    "reed organ", "accordion", "harmonica", "concertina",
    "acoustic guitar (nylon)", "acoustic guitar (steel)",
    "electric guitar (jazz)", "electric guitar (clean)",
    "electric guitar (muted)", "overdriven guitar",
    "distorted guitar", "guitar harmonics",
    "acoustic bass", "electric bass (finger)",
    "electric bass (pick)", "fretless bass",
    "slap bass 1", "slap bass 2", "synth bass 1", "synth bass 2",
    "violin", "viola", "cello", "contrabass",
    "tremolo strings", "pizzicato strings", "orchestral harp", "timpani",
    "string ensemble 1", "string ensemble 2", "synthstrings 1", "synthstrings 2",
    "choir aahs", "voice oohs", "synth voice", "orchestra hit",
    "trumpet", "trombone", "tuba", "muted trumpet",
    "french horn", "brass section", "synthbrass 1", "synthbrass 2",
    "soprano sax", "alto sax", "tenor sax", "baritone sax",
    "oboe", "english horn", "bassoon", "clarinet",
    "piccolo", "flute", "recorder", "pan flute",
    "blown bottle", "shakuhachi", "whistle", "ocarina",
    "lead 1 (square)", "lead 2 (sawtooth)", "lead 3 (calliope)", "lead 4 (chiff)",
    "lead 5 (charang)", "lead 6 (voice)", "lead 7 (fifths)", "lead 8 (bass + lead)",
    "pad 1 (new age)", "pad 2 (warm)", "pad 3 (polysynth)", "pad 4 (choir)",
    "pad 5 (bowed)", "pad 6 (metallic)", "pad 7 (halo)", "pad 8 (sweep)",
    "fx 1 (rain)", "fx 2 (soundtrack)", "fx 3 (crystal)", "fx 4 (atmosphere)",
    "fx 5 (brightness)", "fx 6 (goblins)", "fx 7 (echoes)", "fx 8 (sci-fi)",
    "sitar", "banjo", "shamisen", "koto",
    "kalimba", "bag pipe", "fiddle", "shanai",
    "tinkle bell", "agogo", "steel drums", "woodblock",
    "taiko drum", "melodic tom", "synth drum", "reverse cymbal",
    "guitar fret noise", "breath noise", "seashore", "bird tweet",
    "telephone ring", "helicopter", "applause", "gunshot",
]

_ALIAS_INSTRUMENTOS = {
    "piano": 0,
    "clavecin": 6,
    "celesta": 8,
    "glockenspiel": 9,
    "caja de musica": 10,
    "vibrafono": 11,
    "marimba": 12,
    "xilofono": 13,
    "campanas": 14,
    "organo": 19,
    "acordeon": 21,
    "armonica": 22,
    "guitarra": 24,
    "guitar": 24,
    "guitarra acustica": 24,
    "guitarra electrica": 27,
    "electric guitar": 27,
    "bajo": 32,
    "bass": 32,
    "bajo electrico": 33,
    "electric bass": 33,
    "violin": 40,
    "viola": 41,
    "cello": 42,
    "violonchelo": 42,
    "chelo": 42,
    "contrabajo": 43,
    "arpa": 46,
    "harp": 46,
    "timbales": 47,
    "cuerdas": 48,
    "strings": 48,
    "coro": 52,
    "choir": 52,
    "trompeta": 56,
    "trombon": 57,
    "tuba": 58,
    "corno": 60,
    "trompa": 60,
    "saxofon": 65,
    "sax": 65,
    "oboe": 68,
    "fagot": 70,
    "clarinete": 71,
    "flauta": 73,
    "flauta dulce": 74,
    "flauta de pan": 75,
    "ocarina": 79,
    "sitar": 104,
    "banjo": 105,
}
for _idx, _nombre_gm in enumerate(INSTRUMENTOS_GM):
    _ALIAS_INSTRUMENTOS[_nombre_gm] = _idx


def _normalizar_texto(texto):
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.strip().lower())
        if unicodedata.category(c) != "Mn"
    )


def resolver_instrumento(valor):
    if isinstance(valor, str):
        clave = _normalizar_texto(valor)
        if clave not in _ALIAS_INSTRUMENTOS:
            raise ErrorBazilio(f"instrumento desconocido: «{valor}».")
        return _ALIAS_INSTRUMENTOS[clave]
    if not 0 <= valor <= 127:
        raise ErrorBazilio("El instrumento debe estar entre 0 y 127.")
    return int(valor)


def letra_blanca(k):
    if k < 2:
        return ("A", "B")[k]
    return "CDEFGAB"[(k - 2) % 7]


def tecla_valida(valor):
    if float(valor).is_integer():
        return NOTA_MIN <= valor <= NOTA_MAX
    k = int(valor - 0.5)
    if k == 0:  # A#0 / Bb0
        return True
    return 2 <= k <= NOTA_MAX - 1 and letra_blanca(k) in "CDFGA"


def valor_nota(texto):
    letra = texto[0]
    resto = texto[1:]
    if resto and resto[0] in "#b":
        alteracion = resto[0]
        oct_str = resto[1:]
    else:
        alteracion = None
        oct_str = resto

    octava = int(oct_str) if oct_str else 4

    if octava == 0:
        if letra not in "AB":
            raise ErrorBazilio(f"la nota {texto} no existe en el piano")
        base = 0 if letra == "A" else 1
    else:
        base = 2 + 7 * (octava - 1) + _POSICION[letra]

    if alteracion == "#":
        valor = base + 0.5
    elif alteracion == "b":
        valor = base - 0.5
    else:
        valor = base

    if not tecla_valida(valor):
        raise ErrorBazilio(f"la nota {texto} no existe en el piano")
    return valor


def a_midi_num(valor):
    if not tecla_valida(valor):
        raise ErrorBazilio(f"la nota {valor} no existe en el piano")
    if not float(valor).is_integer():
        return a_midi_num(int(valor - 0.5)) + 1
    k = int(valor)
    if k == 0:
        return 21
    if k == 1:
        return 23
    octava = 1 + (k - 2) // 7
    grado = (k - 2) % 7
    return 12 * (octava + 1) + _SEMITONOS_BLANCA[grado]


class Interprete(BazilioVisitor):
    def __init__(self, entrada=None, salida=None):
        self.procedimientos = {}
        self.marcos = []
        self.tempo = 120
        self.canal_actual = 1
        self.canales = {
            1: {"clave": "sol", "instrumento": 0, "tiempo": 0, "eventos": []}
        }
        self._entrada = entrada if entrada is not None else sys.stdin
        self._tokens_entrada = []
        self._salida = salida if salida is not None else print

    def _canal(self, num=None):
        n = self.canal_actual if num is None else num
        if n not in self.canales:
            self.canales[n] = {
                "clave": "sol",
                "instrumento": 0,
                "tiempo": 0,
                "eventos": [],
            }
        return self.canales[n]

    @property
    def partitura(self):
        """Compatibilidad: devuelve las notas del canal 1."""
        return [e["nota"] for e in self._canal(1)["eventos"]]

    @property
    def instrumento(self):
        return self._canal(1)["instrumento"]

    @property
    def _vars(self):
        return self.marcos[-1]

    def cargar(self, arbol):
        for proc in arbol.procedimiento():
            nombre = proc.PROC_ID().getText()
            params = [v.getText() for v in proc.VAR()]
            if nombre in self.procedimientos:
                raise ErrorBazilio(
                    f"El procedimiento {nombre} está definido más de una vez.")
            if len(set(params)) != len(params):
                raise ErrorBazilio(
                    f"El procedimiento {nombre} repite nombres de parámetros formales.")
            self.procedimientos[nombre] = (params, proc.bloque())

    def ejecutar(self, inicio="Main"):
        self._llamar(inicio, [])

    def _llamar(self, nombre, valores):
        if nombre not in self.procedimientos:
            raise ErrorBazilio(
                f"Se llamó al procedimiento {nombre}, que no está definido.")
        params, bloque = self.procedimientos[nombre]
        if len(params) != len(valores):
            raise ErrorBazilio(
                f"{nombre} espera {len(params)} parámetro(s) y recibió {len(valores)}.")
        self.marcos.append(dict(zip(params, valores)))
        try:
            self.visit(bloque)
        finally:
            self.marcos.pop()

    def visitBloque(self, ctx):
        for instruccion in ctx.instruccion():
            self.visit(instruccion)

    def visitAsignacion(self, ctx):
        valor = self.visit(ctx.expr())
        if isinstance(valor, list):
            valor = list(valor)
        self._vars[ctx.VAR().getText()] = valor

    def visitLectura(self, ctx):
        self._vars[ctx.VAR().getText()] = self._leer_entero()

    def visitEscritura(self, ctx):
        partes = []
        for hijo in list(ctx.getChildren())[1:]:
            if hasattr(hijo, "symbol"):
                partes.append(hijo.getText()[1:-1])
            else:
                partes.append(self._formatear(self.visit(hijo)))
        self._salida(" ".join(partes))

    def visitReproduccion(self, ctx):
        valor = self.visit(ctx.expr())
        canal = self._canal()
        for nota in (valor if isinstance(valor, list) else [valor]):
            nota_a_lilypond(nota)
            canal["eventos"].append({
                "nota": nota,
                "inicio": canal["tiempo"],
                "dur": 1,
            })
            canal["tiempo"] += 1

    def visitInstrumento(self, ctx):
        if ctx.TEXTO() is not None:
            dato = ctx.TEXTO().getText()[1:-1]
        else:
            dato = self._entero(self.visit(ctx.expr()))
        self._canal()["instrumento"] = resolver_instrumento(dato)

    def visitTempo(self, ctx):
        valor = self._entero(self.visit(ctx.expr()))
        if not 20 <= valor <= 300:
            raise ErrorBazilio("El tempo debe estar entre 20 y 300.")
        self.tempo = valor

    def visitCanal(self, ctx):
        n = self._entero(self.visit(ctx.expr()))
        if isinstance(n, float) or not 1 <= n <= MAX_CANALES:
            raise ErrorBazilio(f"El canal debe estar entre 1 y {MAX_CANALES}.")
        self.canal_actual = n
        self._canal(n)

    def visitClave(self, ctx):
        clave = ctx.TEXTO().getText()[1:-1].strip().lower()
        if clave not in ("sol", "fa"):
            raise ErrorBazilio('La clave debe ser "sol" o "fa".')
        self._canal()["clave"] = clave

    def visitSilencio(self, ctx):
        self._canal()["tiempo"] += 1

    def visitInvocacion(self, ctx):
        valores = [self.visit(e) for e in ctx.expr()]
        self._llamar(ctx.PROC_ID().getText(), valores)

    def visitCondicional(self, ctx):
        bloques = ctx.bloque()
        if self._verdadero(self.visit(ctx.expr())):
            self.visit(bloques[0])
        elif len(bloques) > 1:
            self.visit(bloques[1])

    def visitIteracion(self, ctx):
        while self._verdadero(self.visit(ctx.expr())):
            self.visit(ctx.bloque())

    def visitEntero(self, ctx):
        return int(ctx.getText())

    def visitNota(self, ctx):
        return valor_nota(ctx.getText())

    def visitVariable(self, ctx):
        return self._vars.get(ctx.getText(), 0)

    def visitParentesis(self, ctx):
        return self.visit(ctx.expr())

    def visitLista(self, ctx):
        elementos = [self.visit(e) for e in ctx.expr()]
        if any(isinstance(e, list) for e in elementos):
            raise ErrorBazilio(
                "Las listas solo pueden contener enteros o notas.")
        return elementos

    def visitLongitud(self, ctx):
        valor = self.visit(ctx.expr())
        if not isinstance(valor, list):
            raise ErrorBazilio(
                "El operador # solo se puede aplicar a una lista.")
        return len(valor)

    def visitIndice(self, ctx):
        base = self.visit(ctx.expr(0))
        if not isinstance(base, list):
            raise ErrorBazilio(
                "Solo se puede consultar un índice en una lista.")
        i = self._entero(self.visit(ctx.expr(1)))
        self._comprobar_indice(ctx.expr(0).getText(), base, i)
        return base[i - 1]

    def visitAgregado(self, ctx):
        nombre = ctx.VAR().getText()
        lista = self._vars.get(nombre, 0)
        if not isinstance(lista, list):
            raise ErrorBazilio(
                f"{nombre} no es una lista: no se puede usar << con ella.")
        valor = self.visit(ctx.expr())
        if isinstance(valor, list):
            raise ErrorBazilio(
                "Las listas solo pueden contener enteros o notas.")
        lista.append(valor)

    def visitCorta(self, ctx):
        nombre = ctx.VAR().getText()
        lista = self._vars.get(nombre, 0)
        if not isinstance(lista, list):
            raise ErrorBazilio(
                f"{nombre} no es una lista: no se puede usar 8< con ella.")
        i = self._entero(self.visit(ctx.expr()))
        self._comprobar_indice(nombre, lista, i)
        del lista[i - 1]

    def visitMulDiv(self, ctx):
        a, b = self._operandos(ctx)
        op = ctx.op.text
        if op == "*":
            return a * b
        if b == 0:
            raise ErrorBazilio("División por cero.")
        q = _div_c(a, b)
        return q if op == "/" else a - b * q

    def visitSumaResta(self, ctx):
        a, b = self._operandos(ctx)
        return a + b if ctx.op.text == "+" else a - b

    def visitRelacional(self, ctx):
        a, b = self._operandos(ctx)
        return int({"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[ctx.op.text])

    def visitIgualdad(self, ctx):
        a, b = self.visit(ctx.expr(0)), self.visit(ctx.expr(1))
        return int((a == b) if ctx.op.text == "=" else (a != b))

    @staticmethod
    def _entero(valor):
        if isinstance(valor, list):
            raise ErrorBazilio(
                "Se esperaba un entero y se encontró una lista.")
        if isinstance(valor, float) and not valor.is_integer():
            raise ErrorBazilio(
                "no se puede operar con una nota alterada")
        return int(valor)

    def _operandos(self, ctx):
        izquierda = self._entero(self.visit(ctx.expr(0)))
        derecha = self._entero(self.visit(ctx.expr(1)))
        return izquierda, derecha

    @classmethod
    def _verdadero(cls, valor):
        return cls._entero(valor) != 0

    @staticmethod
    def _formatear(valor):
        if isinstance(valor, list):
            return "[" + " ".join(str(x) for x in valor) + "]"
        return str(valor)

    @staticmethod
    def _comprobar_indice(nombre, lista, i):
        n = len(lista)
        if not 1 <= i <= n:
            raise ErrorBazilio(
                f"Índice {i} inexistente en {nombre} (la lista tiene {n} elemento(s); los índices van de 1 a {n}).")

    def _leer_entero(self):
        while not self._tokens_entrada:
            linea = self._entrada.readline()
            if linea == "":
                raise ErrorBazilio(
                    "Se esperaba un entero en la entrada, pero ya no hay más datos.")
            self._tokens_entrada = linea.split()
        token = self._tokens_entrada.pop(0)
        try:
            return int(token)
        except ValueError:
            raise ErrorBazilio(
                f"Se esperaba un entero en la entrada y se leyó «{token}».")


def nota_a_lilypond(valor):
    if not tecla_valida(valor):
        raise ErrorBazilio(
            f"Se intentó tocar el valor {valor}, fuera del rango del piano (0 a 51).")
    es_negra = not float(valor).is_integer()
    base = int(valor - 0.5) if es_negra else int(valor)
    if base < 2:
        letra, octava = ("a", "b")[base], 0
    else:
        k = base - 2
        octava, letra = 1 + k // 7, "cdefgab"[k % 7]
    if es_negra:
        letra += "is"
    marcas = "'" * (octava - 3) if octava > 3 else "," * (3 - octava)
    return f"{letra}{marcas}4"


def _canales_activos(canales):
    return [(num, c) for num, c in sorted(canales.items()) if c["eventos"]]


def _voz_lilypond(num, c):
    fin = 0
    notas = []
    for e in sorted(c["eventos"], key=lambda ev: ev["inicio"]):
        if e["inicio"] > fin:
            notas += ["r4"] * (e["inicio"] - fin)
        notas.append(nota_a_lilypond(e["nota"]))
        fin = e["inicio"] + e["dur"]

    clave = "treble" if c["clave"] == "sol" else "bass"
    nombre_gm = INSTRUMENTOS_GM[c["instrumento"]]
    renglones = [" ".join(notas[i:i + 8]) for i in range(0, len(notas), 8)]
    cuerpo = "\n".join("        " + r for r in renglones)

    return (
        f'    \\new Staff = "canal{num}" {{\n'
        f"      \\clef {clave}\n"
        f'      \\set Staff.midiInstrument = #"{nombre_gm}"\n'
        "      \\absolute {\n"
        f"{cuerpo}\n"
        "      }\n"
        "    }"
    )


def texto_lilypond(canales, tempo=120):
    activos = _canales_activos(canales)
    contenedor = "PianoStaff" if len(activos) == 2 else "StaffGroup"
    pentagramas = "\n".join(_voz_lilypond(num, c) for num, c in activos)
    return (
        '\\version "2.24.4"\n'
        "\\score {\n"
        f"  \\new {contenedor} <<\n"
        f"{pentagramas}\n"
        "  >>\n"
        "  \\layout { }\n"
        f"  \\midi {{ \\tempo 4 = {tempo} }}\n"
        "}\n"
    )


def _vlq(valor):
    partes = [valor & 0x7F]
    valor >>= 7
    while valor:
        partes.append((valor & 0x7F) | 0x80)
        valor >>= 7
    partes.reverse()
    return bytes(partes)


def _chunk_midi(tipo, datos):
    return tipo + len(datos).to_bytes(4, "big") + datos


def bytes_midi(canales, tempo=120):
    """Genera un archivo MIDI estándar de formato 1 con una pista por canal."""
    activos = _canales_activos(canales)
    ticks_por_negra = 480
    microsegundos = int(round(60_000_000 / tempo))

    # Pista 0: Tempo maestro
    pista_tempo = bytearray()
    pista_tempo += b"\x00\xFF\x51\x03" + microsegundos.to_bytes(3, "big")
    pista_tempo += b"\x00\xFF\x2F\x00"
    pistas = [_chunk_midi(b"MTrk", bytes(pista_tempo))]

    # Una pista por cada canal activo
    for idx, (_num, c) in enumerate(activos):
        midi_ch = idx if idx < 9 else idx + 1  # Evitar canal 10 (percusión GM)
        pista = bytearray()
        pista += b"\x00" + bytes([0xC0 | midi_ch, c["instrumento"]])

        mensajes = []
        for e in c["eventos"]:
            t_ini = e["inicio"] * ticks_por_negra
            t_fin = (e["inicio"] + e["dur"]) * ticks_por_negra
            nota_m = a_midi_num(e["nota"])
            mensajes.append((t_ini, 1, bytes([0x90 | midi_ch, nota_m, 80])))
            mensajes.append((t_fin, 0, bytes([0x80 | midi_ch, nota_m, 0])))

        mensajes.sort(key=lambda m: (m[0], m[1]))
        tick_anterior = 0
        for tick, _prio, msg in mensajes:
            pista += _vlq(tick - tick_anterior) + msg
            tick_anterior = tick

        pista += b"\x00\xFF\x2F\x00"
        pistas.append(_chunk_midi(b"MTrk", bytes(pista)))

    cabecera = _chunk_midi(
        b"MThd",
        (1).to_bytes(2, "big")
        + len(pistas).to_bytes(2, "big")
        + ticks_por_negra.to_bytes(2, "big"),
    )
    return cabecera + b"".join(pistas)


def generar_salida(canales, base, solo_ly=False, aviso=print, tempo=120, ruta_fuente=None):
    ruta_ly = base + ".ly"
    codigo_ly = texto_lilypond(canales, tempo=tempo)
    with open(ruta_ly, "w", encoding="utf-8") as f:
        f.write(codigo_ly)
    generados = [ruta_ly]
    if solo_ly:
        return generados

    if ruta_fuente and os.path.exists(ruta_fuente):
        destino_bzl = base + ".bzl"
        if os.path.abspath(ruta_fuente) != os.path.abspath(destino_bzl):
            shutil.copy2(ruta_fuente, destino_bzl)
        generados.insert(0, destino_bzl)

    # Generar archivo .mid multipista (Formato 1)
    ruta_mid = base + ".mid"
    with open(ruta_mid, "wb") as f:
        f.write(bytes_midi(canales, tempo=tempo))
    generados.append(ruta_mid)

    def correr(cmd, descripcion):
        if shutil.which(cmd[0]) is None:
            aviso(f"Aviso: no se encontró «{cmd[0]}», no se generó {descripcion}.")
            return False
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            detalle = r.stderr.strip()[-400:]
            aviso(f"Aviso: falló {cmd[0]} al generar {descripcion}:\n{detalle}")
            return False
        return True

    ruta_ly_abs = os.path.abspath(ruta_ly)
    base_abs = os.path.abspath(base)

    if correr(["lilypond", "-o", base_abs, ruta_ly_abs], "el PDF de la partitura"):
        if os.path.exists(base + ".pdf"):
            generados.append(base + ".pdf")

    soundfonts = [
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
        "/usr/share/soundfonts/FluidR3_GM.sf2",
        "/usr/share/soundfonts/default.sf2",
    ]
    sf2_path = next((sf for sf in soundfonts if os.path.exists(sf)), None)

    if os.path.exists(ruta_mid) and sf2_path and shutil.which("fluidsynth"):
        if correr(["fluidsynth", "-ni", "-F", base + ".wav", sf2_path, ruta_mid], "el WAV"):
            generados.append(base + ".wav")

    if os.path.exists(base + ".wav") and shutil.which("ffmpeg"):
        if correr(["ffmpeg", "-y", "-loglevel", "error", "-i", base + ".wav",
                   "-codec:a", "libmp3lame", "-qscale:a", "2", base + ".mp3"], "el MP3"):
            generados.append(base + ".mp3")

    return generados


def principal(argv):
    solo_ly = "--solo-ly" in argv
    args = [a for a in argv[1:] if not a.startswith("--")]
    if not args:
        print("Uso: python3 bazilio.py programa.bzl [Procedimiento] [--solo-ly]")
        return 2
    ruta = args[0]
    inicio = args[1] if len(args) > 1 else "Main"
    try:
        arbol = parsear(FileStream(ruta, encoding="utf-8"))
        interprete = Interprete()
        interprete.cargar(arbol)
        interprete.ejecutar(inicio)
        if _canales_activos(interprete.canales):
            nombre_prueba = os.path.splitext(os.path.basename(ruta))[0]
            if solo_ly:
                base = os.path.splitext(ruta)[0]
            else:
                carpeta_salida = os.path.join("resultados", nombre_prueba)
                os.makedirs(carpeta_salida, exist_ok=True)
                base = os.path.join(carpeta_salida, nombre_prueba)

            archivos = generar_salida(
                interprete.canales,
                base,
                solo_ly=solo_ly,
                tempo=interprete.tempo,
                ruta_fuente=ruta,
            )
            nombres = ", ".join(os.path.relpath(a) for a in archivos)
            print("Archivos generados: " + nombres, file=sys.stderr)
    except ErrorBazilio as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    sys.setrecursionlimit(200000)
    threading.stack_size(512 * 1024 * 1024)
    resultado = []
    hilo = threading.Thread(target=lambda: resultado.append(principal(sys.argv)))
    hilo.start()
    hilo.join()
    sys.exit(resultado[0] if resultado else 1)