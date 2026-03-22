#!/usr/bin/env python3
"""
Círculo de quintas con tkinter. Audio solo con biblioteca estándar:
genera WAV (nota o tríada) y reproduce con el reproductor del sistema.
"""

from __future__ import annotations

import math
import os
import platform
import struct
import subprocess
import tempfile
import threading
import wave

import tkinter as tk
from tkinter import font as tkfont

# Doce sectores en orden horario (quintas ascendentes desde Do arriba).
NOTAS = [
    ("Do", 60),
    ("Sol", 67),
    ("Re", 62),
    ("La", 69),
    ("Mi", 64),
    ("Si", 71),
    ("Fa\nsostenido", 66),
    ("Re\nbemol", 61),
    ("La\nbemol", 68),
    ("Mi\nbemol", 63),
    ("Si\nbemol", 70),
    ("Fa", 65),
]

# Clase de altura (0=Do) por índice de sector.
PC_POR_SECTOR = [NOTAS[i][1] % 12 for i in range(12)]

# Índice de sector por clase de altura (cada PC aparece una vez en el círculo).
SECTOR_POR_PC = {PC_POR_SECTOR[i]: i for i in range(12)}

# Nombres cortos para acordes / tónica (una grafía por PC).
NOMBRE_PC = [
    "Do",
    "Re bemol",
    "Re",
    "Mi bemol",
    "Mi",
    "Fa",
    "Fa sostenido",
    "Sol",
    "La bemol",
    "La",
    "Si bemol",
    "Si",
]

# Opciones de tónica en el mismo orden que NOMBRE_PC (PC 0..11).
TONICAS_OPCION = [(NOMBRE_PC[p], p) for p in range(12)]

MODOS = ("Mayor", "Menor natural", "Menor armónico")

# Intervalos de escala desde la tónica (semitonos).
ESCALA_MAYOR = (0, 2, 4, 5, 7, 9, 11)
ESCALA_MENOR_NAT = (0, 2, 3, 5, 7, 8, 10)
ESCALA_MENOR_ARM = (0, 2, 3, 5, 7, 8, 11)

# Calidad de tríada por grado I..VII (índice 0..6): "M" mayor, "m" menor, "dim", "aug"
TRIADAS_MAYOR = ("M", "m", "m", "M", "M", "m", "dim")
TRIADAS_MENOR_NAT = ("m", "dim", "M", "m", "m", "M", "M")
TRIADAS_MENOR_ARM = ("m", "dim", "aug", "m", "M", "M", "dim")

# Orden pedagógico para listar en el panel (índices de grado 0..6).
# Mayor: I, IV, V, vi, ii, iii, vii°
ORDEN_MAYOR = (0, 3, 4, 5, 1, 2, 6)
# Menor natural: i, iv, v, VI, VII, III, ii°
ORDEN_MENOR_NAT = (0, 3, 4, 5, 6, 2, 1)
# Menor armónico: i, V, iv, VI, III+, vii°, ii°
ORDEN_MENOR_ARM = (0, 4, 3, 5, 2, 6, 1)

ROMANOS_MAYOR = ("I", "ii", "iii", "IV", "V", "vi", "vii°")
ROMANOS_MENOR = ("i", "ii°", "III", "iv", "v", "VI", "VII")
ROMANOS_MENOR_ARM = ("i", "ii°", "III+", "iv", "V", "VI", "vii°")


def color_hex_invertido(hex_color: str) -> str:
    """Invierte RGB (#RRGGBB) para contrastar con el fondo del sector."""
    s = hex_color.strip().lstrip("#")
    if len(s) != 6:
        return "#f4f4f5"
    r = int(s[0:2], 16)
    g = int(s[2:4], 16)
    b = int(s[4:6], 16)
    return f"#{255 - r:02x}{255 - g:02x}{255 - b:02x}"


def midi_a_hz(nota_midi: float) -> float:
    return 440.0 * (2.0 ** ((nota_midi - 69.0) / 12.0))


def _sobre_muestra(i: int, n: int, ataque: int, liberacion: int) -> float:
    env = 1.0
    if i < ataque and ataque > 0:
        env = i / ataque
    elif i > n - liberacion and liberacion > 0:
        env = max(0.0, (n - i) / liberacion)
    return env


def generar_wav_mono(
    ruta: str,
    frecuencia_hz: float,
    duracion_s: float = 0.38,
    muestras_por_s: int = 44100,
    volumen: float = 0.28,
) -> None:
    n = int(muestras_por_s * duracion_s)
    ataque = int(0.012 * muestras_por_s)
    liberacion = int(0.06 * muestras_por_s)
    frames = bytearray()
    for i in range(n):
        t = i / muestras_por_s
        env = _sobre_muestra(i, n, ataque, liberacion)
        muestra = volumen * env * math.sin(2.0 * math.pi * frecuencia_hz * t)
        val = int(max(-32767, min(32767, muestra * 32767)))
        frames.extend(struct.pack("<h", val))

    with wave.open(ruta, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(muestras_por_s)
        wf.writeframes(bytes(frames))


def generar_wav_acorde(
    ruta: str,
    notas_midi: list[int],
    duracion_s: float = 0.45,
    muestras_por_s: int = 44100,
    volumen: float = 0.22,
) -> None:
    if not notas_midi:
        return
    freqs = [midi_a_hz(m) for m in notas_midi]
    n = int(muestras_por_s * duracion_s)
    ataque = int(0.012 * muestras_por_s)
    liberacion = int(0.06 * muestras_por_s)
    # Reparto de volumen entre voces + cabeza de mezcla para no saturar
    escala_voz = volumen / max(1, len(freqs)) ** 0.65
    frames = bytearray()
    for i in range(n):
        t = i / muestras_por_s
        env = _sobre_muestra(i, n, ataque, liberacion)
        s = 0.0
        for f in freqs:
            s += escala_voz * env * math.sin(2.0 * math.pi * f * t)
        s = max(-1.0, min(1.0, s))
        val = int(max(-32767, min(32767, s * 32767)))
        frames.extend(struct.pack("<h", val))

    with wave.open(ruta, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(muestras_por_s)
        wf.writeframes(bytes(frames))


def _reproducir_wav(ruta: str) -> None:
    sistema = platform.system()
    try:
        if sistema == "Windows":
            import winsound

            winsound.PlaySound(ruta, winsound.SND_FILENAME | winsound.SND_ASYNC)
            return
        if sistema == "Darwin":
            subprocess.Popen(
                ["afplay", ruta],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        for comando in (
            ["aplay", "-q", ruta],
            ["paplay", ruta],
        ):
            try:
                subprocess.Popen(
                    comando,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except FileNotFoundError:
                continue
    finally:

        def borrar_mas_tarde() -> None:
            import time

            time.sleep(1.4)
            try:
                os.unlink(ruta)
            except OSError:
                pass

        threading.Thread(target=borrar_mas_tarde, daemon=True).start()


def tocar_nota(nota_midi: int) -> None:
    f = midi_a_hz(nota_midi)
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    try:
        generar_wav_mono(tmp.name, f)
        _reproducir_wav(tmp.name)
    except OSError:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def tocar_acorde(notas_midi: list[int]) -> None:
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    try:
        generar_wav_acorde(tmp.name, notas_midi)
        _reproducir_wav(tmp.name)
    except OSError:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def triada_midi_desde_raiz(raiz_midi: int, calidad: str) -> list[int]:
    r = raiz_midi
    if calidad == "M":
        return [r, r + 4, r + 7]
    if calidad == "m":
        return [r, r + 3, r + 7]
    if calidad == "dim":
        return [r, r + 3, r + 6]
    if calidad == "aug":
        return [r, r + 4, r + 8]
    return [r, r + 4, r + 7]


def _escala_y_triadas(modo: str) -> tuple[tuple[int, ...], tuple[str, ...], tuple[int, ...], tuple[str, ...]]:
    if modo == "Mayor":
        return ESCALA_MAYOR, TRIADAS_MAYOR, ORDEN_MAYOR, ROMANOS_MAYOR
    if modo == "Menor natural":
        return ESCALA_MENOR_NAT, TRIADAS_MENOR_NAT, ORDEN_MENOR_NAT, ROMANOS_MENOR
    return ESCALA_MENOR_ARM, TRIADAS_MENOR_ARM, ORDEN_MENOR_ARM, ROMANOS_MENOR_ARM


def grado_de_pc_en_escala(tonica_pc: int, modo: str, pc: int) -> int | None:
    escala, _, _, _ = _escala_y_triadas(modo)
    for g, inter in enumerate(escala):
        if (tonica_pc + inter) % 12 == pc:
            return g
    return None


def acorde_para_clic(
    tonica_pc: int,
    modo: str,
    sector_idx: int,
) -> list[int]:
    """Tríada diatónica si el PC del sector está en la escala; si no, mayor en ese sector."""
    raiz_midi = NOTAS[sector_idx][1]
    pc = raiz_midi % 12
    g = grado_de_pc_en_escala(tonica_pc, modo, pc)
    _, triadas, _, _ = _escala_y_triadas(modo)
    if g is not None:
        calidad = triadas[g]
    else:
        calidad = "M"
    return triada_midi_desde_raiz(raiz_midi, calidad)


def texto_panel_tonalidad(tonica_pc: int, modo: str) -> str:
    escala, triadas, orden, romanos = _escala_y_triadas(modo)
    nombre_t = NOMBRE_PC[tonica_pc]
    lineas = [
        f"En {nombre_t} {modo.lower()}: acordes diatónicos (orden de uso típico)",
        "",
    ]
    for o in orden:
        inter = escala[o]
        rpc = (tonica_pc + inter) % 12
        rom = romanos[o]
        cal = triadas[o]
        nombre_raiz = NOMBRE_PC[rpc]
        if cal == "M":
            suf = "mayor"
        elif cal == "m":
            suf = "menor"
        elif cal == "dim":
            suf = "disminuido"
        else:
            suf = "aumentado"
        lineas.append(f"  {rom:4} — {nombre_raiz} {suf}")
    lineas.append("")
    lineas.append(
        "Clic en modo acorde: tríada del grado si la nota está en la escala; "
        "si no, tríada mayor sobre esa fundamental."
    )
    return "\n".join(lineas)


def pcs_diatonicos(tonica_pc: int, modo: str) -> set[int]:
    escala, _, _, _ = _escala_y_triadas(modo)
    return {(tonica_pc + x) % 12 for x in escala}


def _angulo_tk_grados(dx: float, dy: float) -> float:
    a = math.degrees(math.atan2(-dy, dx))
    while a < 0.0:
        a += 360.0
    while a >= 360.0:
        a -= 360.0
    return a


def _angulo_en_sector(theta: float, centro: float) -> bool:
    lo = (centro - 15.0) % 360.0
    hi = (centro + 15.0) % 360.0
    if lo <= hi:
        return lo <= theta <= hi
    return theta >= lo or theta <= hi


def indice_por_click(
    cx: float,
    cy: float,
    x: float,
    y: float,
    r_outer: float,
    r_inner: float,
) -> int | None:
    dx, dy = x - cx, y - cy
    dist = math.hypot(dx, dy)
    margen_int = max(6.0, r_inner * 0.06)
    margen_ext = max(10.0, r_outer * 0.02)
    if dist < r_inner + margen_int or dist > r_outer + margen_ext:
        return None
    theta = _angulo_tk_grados(dx, dy)
    for i in range(12):
        centro = (90.0 - 30.0 * i) % 360.0
        if _angulo_en_sector(theta, centro):
            return i
    return 0


def intentar_maximizar(raiz: tk.Tk) -> None:
    try:
        if platform.system() == "Windows":
            raiz.state("zoomed")
        else:
            raiz.attributes("-zoomed", True)
    except tk.TclError:
        pass


def main() -> None:
    raiz = tk.Tk()
    raiz.title("Círculo de quintas")
    # Lienzo del círculo ~300 % respecto al diseño anterior (860 px): objetivo 2580, acotado al monitor.
    panel_izq_estimado = 360
    canvas_objetivo = 2580
    sw = max(raiz.winfo_screenwidth(), 1024)
    sh = max(raiz.winfo_screenheight(), 768)
    ancho_disponible = max(400, sw - panel_izq_estimado - 32)
    W = min(canvas_objetivo, ancho_disponible)

    geo_w = min(panel_izq_estimado + W + 24, sw)
    geo_h = min(W + 72, sh)
    raiz.geometry(f"{geo_w}x{geo_h}")
    raiz.minsize(min(geo_w, sw), min(720, geo_h))

    paned = tk.PanedWindow(raiz, orient=tk.HORIZONTAL, sashwidth=6, bg="#252830")
    paned.pack(fill=tk.BOTH, expand=True)

    panel_izq = tk.Frame(paned, padx=14, pady=12)
    paned.add(panel_izq, minsize=320)

    fuente_ctrl = tkfont.Font(family="DejaVu Sans", size=11)
    fuente_tit = tkfont.Font(family="DejaVu Sans", size=13, weight="bold")

    tk.Label(panel_izq, text="Sonido al hacer clic", font=fuente_tit).pack(anchor=tk.W)
    modo_audio = tk.StringVar(value="nota")
    f_audio = tk.Frame(panel_izq)
    f_audio.pack(anchor=tk.W, pady=(4, 12))
    tk.Radiobutton(
        f_audio,
        text="Nota",
        variable=modo_audio,
        value="nota",
        font=fuente_ctrl,
    ).pack(side=tk.LEFT, padx=(0, 16))
    tk.Radiobutton(
        f_audio,
        text="Acorde (tríada)",
        variable=modo_audio,
        value="acorde",
        font=fuente_ctrl,
    ).pack(side=tk.LEFT)

    tk.Label(panel_izq, text="Tonalidad de referencia", font=fuente_tit).pack(anchor=tk.W, pady=(8, 0))
    tk.Label(panel_izq, text="Tónica", font=fuente_ctrl).pack(anchor=tk.W)
    tonica_var = tk.StringVar(value=TONICAS_OPCION[0][0])
    nombres_tonica = [t[0] for t in TONICAS_OPCION]
    om_tonica = tk.OptionMenu(panel_izq, tonica_var, *nombres_tonica)
    om_tonica.config(font=fuente_ctrl, width=22)
    om_tonica.pack(anchor=tk.W, pady=(2, 8))

    tk.Label(panel_izq, text="Modo", font=fuente_ctrl).pack(anchor=tk.W)
    modo_var = tk.StringVar(value=MODOS[0])
    om_modo = tk.OptionMenu(panel_izq, modo_var, *MODOS)
    om_modo.config(font=fuente_ctrl, width=22)
    om_modo.pack(anchor=tk.W, pady=(2, 12))

    tk.Label(panel_izq, text="Acordes en esta tonalidad", font=fuente_tit).pack(anchor=tk.W)
    texto_ayuda = tk.Text(
        panel_izq,
        height=22,
        width=42,
        font=("DejaVu Sans Mono", 10),
        wrap=tk.WORD,
        state=tk.DISABLED,
        bg="#12141a",
        fg="#d1d5db",
        insertbackground="#e5e7eb",
        relief=tk.FLAT,
        padx=8,
        pady=8,
    )
    texto_ayuda.pack(fill=tk.BOTH, expand=True, pady=(6, 10))

    aviso = tk.Label(
        panel_izq,
        text="Audio: Python estándar. En Linux suele hacer falta aplay o paplay.",
        fg="#6b7280",
        font=("DejaVu Sans", 9),
        wraplength=360,
        justify=tk.LEFT,
    )
    aviso.pack(anchor=tk.W)

    # --- Canvas derecha (W ya calculado arriba) ---
    canvas = tk.Canvas(
        paned,
        width=W,
        height=W,
        bg="#1a1d24",
        highlightthickness=0,
    )
    paned.add(canvas, minsize=min(W, 800))

    cx = cy = W / 2.0
    r = W * 0.42
    r_inner = W * 0.12
    escala_ui = W / 860.0
    grosor_arco = max(2, int(3 * escala_ui))
    grosor_resal = max(4, int(5 * escala_ui))
    grosor_tonica = max(5, int(6 * escala_ui))

    colores = [
        "#3d5a80",
        "#98c1d9",
        "#ee6c4d",
        "#293241",
        "#e0fbfc",
        "#3d5a80",
        "#98c1d9",
        "#ee6c4d",
        "#293241",
        "#e0fbfc",
        "#3d5a80",
        "#98c1d9",
    ]

    # Etiquetas del círculo al 50 % del tamaño escalado anterior
    tam_etiqueta = max(8, min(28, int(10 * escala_ui)))
    tam_centro = max(6, min(18, int(6 * escala_ui)))
    fuente = tkfont.Font(family="DejaVu Sans", size=tam_etiqueta, weight="bold")
    fuente_peq = tkfont.Font(family="DejaVu Sans", size=tam_centro)

    arc_ids: list[int] = []
    for i, ((nombre, _), color) in enumerate(zip(NOTAS, colores)):
        centro = (90.0 - 30.0 * i) % 360.0
        inicio = (centro - 15.0) % 360.0
        aid = canvas.create_arc(
            cx - r,
            cy - r,
            cx + r,
            cy + r,
            start=inicio,
            extent=30.0,
            fill=color,
            outline="#0d0f14",
            width=grosor_arco,
            style=tk.PIESLICE,
            tags=("sector", f"s{i}"),
        )
        arc_ids.append(aid)

    canvas.create_oval(
        cx - r_inner,
        cy - r_inner,
        cx + r_inner,
        cy + r_inner,
        fill="#12141a",
        outline="#2b3240",
        width=grosor_arco,
    )
    canvas.create_text(
        cx,
        cy,
        text="Quintas\n(click)",
        fill="#8b93a8",
        font=fuente_peq,
        justify=tk.CENTER,
    )

    for i, (nombre, _) in enumerate(NOTAS):
        ctr = math.radians((90.0 - 30.0 * i) % 360.0)
        rad_txt = r_inner + (r - r_inner) * 0.55
        tx = cx + rad_txt * math.cos(ctr)
        ty = cy - rad_txt * math.sin(ctr)
        fill_etiqueta = color_hex_invertido(colores[i])
        canvas.create_text(tx, ty, text=nombre, fill=fill_etiqueta, font=fuente, tags="label")

    def tonica_pc_actual() -> int:
        nombre = tonica_var.get()
        for lbl, pc in TONICAS_OPCION:
            if lbl == nombre:
                return pc
        return 0

    def actualizar_ayuda_y_resaltado(*_args: object) -> None:
        tpc = tonica_pc_actual()
        modo = modo_var.get()
        txt = texto_panel_tonalidad(tpc, modo)
        texto_ayuda.config(state=tk.NORMAL)
        texto_ayuda.delete("1.0", tk.END)
        texto_ayuda.insert(tk.END, txt)
        texto_ayuda.config(state=tk.DISABLED)

        diat = pcs_diatonicos(tpc, modo)
        for i in range(12):
            pc_i = PC_POR_SECTOR[i]
            base_w = grosor_arco
            base_outline = "#0d0f14"
            if pc_i == tpc:
                outline, width = "#f4a261", grosor_tonica
            elif pc_i in diat:
                outline, width = "#a8dadc", grosor_resal
            else:
                outline, width = base_outline, base_w
            canvas.itemconfig(arc_ids[i], outline=outline, width=width)

    tonica_var.trace_add("write", actualizar_ayuda_y_resaltado)
    modo_var.trace_add("write", actualizar_ayuda_y_resaltado)
    actualizar_ayuda_y_resaltado()

    def al_click(event: tk.Event) -> None:
        idx = indice_por_click(cx, cy, float(event.x), float(event.y), r, r_inner)
        if idx is None:
            return
        if modo_audio.get() == "nota":
            _, midi = NOTAS[idx]
            threading.Thread(target=tocar_nota, args=(midi,), daemon=True).start()
        else:
            tpc = tonica_pc_actual()
            modo = modo_var.get()
            notas = acorde_para_clic(tpc, modo, idx)
            threading.Thread(target=tocar_acorde, args=(notas,), daemon=True).start()

    canvas.bind("<Button-1>", al_click)

    intentar_maximizar(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
