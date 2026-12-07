import os
import re
import datetime
import configparser
import platform
import subprocess
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm


def obtener_nombre_empresa():
    config = configparser.ConfigParser()
    nombre_defecto = "MI EMPRESA"
    ruta_config = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.ini")
    if os.path.exists(ruta_config):
        try:
            config.read(ruta_config, encoding="utf-8")
            sec = "Parametros" if "Parametros" in config else ("parametros" if "parametros" in config else None)
            if sec and "empresa" in config[sec]:
                nombre = config[sec]["empresa"].strip()
                if nombre:
                    return nombre.upper()
        except Exception:
            pass
    return nombre_defecto


def generar_pdf_prestamos(nombre_proveedor, resumen_items, movimientos, filtro_item="Todos", filename=None):
    """Genera un PDF A4 con el resumen por ítem y el detalle de cuenta corriente de préstamos."""
    ruta_script = os.path.dirname(os.path.abspath(__file__))
    carpeta_impresiones = os.path.join(ruta_script, "impresiones")
    os.makedirs(carpeta_impresiones, exist_ok=True)

    if not filename:
        fecha_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_limpio = re.sub(r'[^A-Za-z0-9_-]+', '_', nombre_proveedor.strip())
        filename = f"Prestamos_{nombre_limpio}_{fecha_str}.pdf"

    filepath = os.path.join(carpeta_impresiones, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm
    )

    story = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=15,
        leading=18,
        textColor=colors.HexColor("#1a202c"),
        alignment=0
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#2d3748")
    )
    section_style = ParagraphStyle(
        'SectionTitle',
        parent=styles['Heading2'],
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#1a5276"),
        spaceBefore=6,
        spaceAfter=4
    )
    cell_style = ParagraphStyle(
        'CellText',
        parent=styles['Normal'],
        fontSize=8,
        leading=10
    )
    cell_style_bold = ParagraphStyle(
        'CellTextBold',
        parent=styles['Normal'],
        fontSize=8,
        leading=10,
        fontName="Helvetica-Bold"
    )
    cell_right = ParagraphStyle(
        'CellRight',
        parent=cell_style,
        alignment=2
    )
    cell_right_bold = ParagraphStyle(
        'CellRightBold',
        parent=cell_style_bold,
        alignment=2
    )

    # 1. Encabezado
    empresa = escape(obtener_nombre_empresa())
    fecha_emision = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    story.append(Paragraph(f"<b>{empresa}</b>", title_style))
    story.append(Paragraph("<b>ESTADO DE CUENTA - PRÉSTAMO DE ARTÍCULOS A PROVEEDORES</b>", subtitle_style))
    story.append(Paragraph(f"<b>Proveedor:</b> {escape(str(nombre_proveedor))}", subtitle_style))
    if filtro_item and filtro_item != "Todos":
        story.append(Paragraph(f"<b>Filtro Ítem:</b> {escape(str(filtro_item))}", subtitle_style))
    story.append(Paragraph(f"<b>Fecha de Emisión:</b> {fecha_emision}", subtitle_style))
    story.append(Spacer(1, 8))

    # 2. Resumen de saldos por ítem
    story.append(Paragraph("1. Resumen de Saldos Pendientes por Ítem", section_style))
    resumen_headers = ["Ítem", "Total Prestado", "Total Devuelto", "Saldo Pendiente"]
    resumen_data = [[Paragraph(f"<b>{h}</b>", cell_style_bold) for h in resumen_headers]]

    sum_prest = 0
    sum_dev = 0
    sum_saldo = 0

    if resumen_items:
        for r in resumen_items:
            p_val = int(r.get("prestado", 0))
            d_val = int(r.get("devuelto", 0))
            s_val = int(r.get("saldo", p_val - d_val))
            sum_prest += p_val
            sum_dev += d_val
            sum_saldo += s_val
            resumen_data.append([
                Paragraph(escape(str(r.get("item", ""))), cell_style_bold),
                Paragraph(f"{p_val:,}", cell_right),
                Paragraph(f"{d_val:,}", cell_right),
                Paragraph(f"{s_val:,}", cell_right_bold)
            ])
        resumen_data.append([
            Paragraph("<b>TOTAL GENERAL (UNIDADES)</b>", cell_style_bold),
            Paragraph(f"<b>{sum_prest:,}</b>", cell_right_bold),
            Paragraph(f"<b>{sum_dev:,}</b>", cell_right_bold),
            Paragraph(f"<b>{sum_saldo:,}</b>", cell_right_bold)
        ])
    else:
        resumen_data.append([Paragraph("Sin saldos registrados", cell_style), "", "", ""])

    t_res = Table(resumen_data, colWidths=[230, 95, 95, 105], repeatRows=1)
    res_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#d6e4f0")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#a0aec0")),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]
    if resumen_items:
        res_style.append(('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#edf2f7")))
    t_res.setStyle(TableStyle(res_style))
    story.append(t_res)
    story.append(Spacer(1, 10))

    # 3. Detalle de movimientos
    story.append(Paragraph("2. Detalle de Movimientos", section_style))
    headers = ["Fecha", "Comp.", "Ítem", "Tipo", "Prest. (+)", "Dev. (-)", "Saldo Ítem", "Observaciones"]
    table_data = [[Paragraph(f"<b>{h}</b>", cell_style_bold) for h in headers]]

    for m in movimientos:
        table_data.append([
            Paragraph(escape(str(m.get("fecha", ""))), cell_style),
            Paragraph(escape(str(m.get("comprobante", ""))), cell_style),
            Paragraph(escape(str(m.get("item", ""))), cell_style),
            Paragraph(escape(str(m.get("tipo", ""))), cell_style),
            Paragraph(escape(str(m.get("prestado", ""))), cell_right),
            Paragraph(escape(str(m.get("devuelto", ""))), cell_right),
            Paragraph(escape(str(m.get("saldo", ""))), cell_right_bold),
            Paragraph(escape(str(m.get("observaciones", ""))), cell_style),
        ])

    # Ancho útil A4 con márgenes 12mm c/u ≈ 527 pt
    t_mov = Table(table_data, colWidths=[68, 52, 72, 58, 46, 44, 52, 133], repeatRows=1)
    t_mov.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#edf2f7")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e0")),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(t_mov)
    story.append(Spacer(1, 24))

    # 4. Firmas
    firmas_data = [
        ["____________________________________", "____________________________________"],
        [Paragraph("Firma Proveedor / Retira", ParagraphStyle('F1', parent=cell_style, alignment=1)),
         Paragraph("Firma Responsable de Empresa", ParagraphStyle('F2', parent=cell_style, alignment=1))]
    ]
    t_firmas = Table(firmas_data, colWidths=[260, 260])
    t_firmas.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    story.append(t_firmas)

    doc.build(story)
    return filepath


def abrir_pdf(filepath):
    sistema = platform.system()
    try:
        if sistema == "Windows":
            os.startfile(filepath)
        elif sistema == "Darwin":
            subprocess.Popen(["open", filepath])
        else:
            subprocess.Popen(["xdg-open", filepath])
    except Exception as e:
        print(f"Error al abrir el PDF: {e}")
