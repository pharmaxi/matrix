# -*- coding: utf-8 -*-
"""PharmaIntel High ROI Improvement PPT Generator - Professional Visual Edition
Enhanced with charts, flowcharts, diagrams, figure captions, and text-image integration.
"""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.oxml.ns import qn
import os
import math

# ============================================================
# COLOR PALETTE - Professional Design System
# ============================================================
C = {
    'primary': RGBColor(0x1A, 0x73, 0xE8),
    'primary_light': RGBColor(0xBB, 0xDE, 0xFB),
    'primary_dark': RGBColor(0x0D, 0x47, 0xA1),
    'secondary': RGBColor(0x00, 0x96, 0x88),
    'secondary_light': RGBColor(0xB2, 0xDF, 0xDB),
    'accent': RGBColor(0xFF, 0x57, 0x22),
    'accent_light': RGBColor(0xFF, 0xCC, 0xBC),
    'dark': RGBColor(0x21, 0x21, 0x21),
    'dark_secondary': RGBColor(0x42, 0x42, 0x42),
    'gray': RGBColor(0x75, 0x75, 0x75),
    'gray_light': RGBColor(0xBD, 0xBD, 0xBD),
    'light_gray': RGBColor(0xF5, 0xF5, 0xF5),
    'white': RGBColor(0xFF, 0xFF, 0xFF),
    'red': RGBColor(0xD3, 0x2F, 0x2F),
    'red_light': RGBColor(0xEF, 0x9A, 0x9A),
    'green': RGBColor(0x38, 0x8E, 0x3C),
    'green_light': RGBColor(0xC8, 0xE6, 0xC9),
    'orange': RGBColor(0xF5, 0x7C, 0x00),
    'orange_light': RGBColor(0xFF, 0xE0, 0xB2),
    'blue': RGBColor(0x19, 0x76, 0xD2),
    'blue_light': RGBColor(0xBB, 0xDE, 0xFB),
    'purple': RGBColor(0x7B, 0x1F, 0xA2),
    'purple_light': RGBColor(0xE1, 0xBE, 0xEE),
    'teal': RGBColor(0x00, 0x79, 0x6B),
    'teal_light': RGBColor(0xB2, 0xDF, 0xDB),
    'yellow': RGBColor(0xFF, 0xC1, 0x07),
    'yellow_light': RGBColor(0xFF, 0xEC, 0xB3),
    'd': RGBColor(0x21, 0x21, 0x21),
    'w': RGBColor(0xFF, 0xFF, 0xFF),
    'g': RGBColor(0x75, 0x75, 0x75),
    'r': RGBColor(0xD3, 0x2F, 0x2F),
    'b': RGBColor(0x19, 0x76, 0xD2),
    'o': RGBColor(0xF5, 0x7C, 0x00),
    'gr': RGBColor(0x38, 0x8E, 0x3C),
    'a': RGBColor(0x1A, 0x73, 0xE8),
    'pu': RGBColor(0x7B, 0x1F, 0xA2),
    's': RGBColor(0x00, 0x96, 0x88),
    'p': RGBColor(0x1A, 0x73, 0xE8),
    'y': RGBColor(0xFF, 0xC1, 0x07),
}

# Chart color palette for data visualization
CHART_COLORS = [
    C['primary'], C['secondary'], C['accent'], C['purple'],
    C['teal'], C['orange'], C['red'], C['blue'],
]

FIGURE_COUNTER = [0]  # Global figure numbering counter

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

# ============================================================
# HELPER: Text formatting with Chinese font support
# ============================================================
def set_chinese_font(run, size=Pt(12), bold=False, color=None):
    """Set font with Chinese compatibility"""
    run.font.size = size
    run.font.bold = bold
    if color:
        run.font.color.rgb = color
    run.font.name = 'Microsoft YaHei'
    r = run._r
    rPr = r.get_or_add_rPr()
    rPr.attrib.clear()
    rPr.set(qn('a:eastAsia'), 'Microsoft YaHei')

def add_text_to_shape(shape, text, font_size=Pt(11), bold=False, color=None, align=PP_ALIGN.LEFT):
    """Add formatted text to a shape"""
    tf = shape.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.text = text
    set_chinese_font(p.runs[0], font_size, bold, color)

def add_paragraph(text_frame, text, font_size=Pt(11), bold=False, color=None, align=PP_ALIGN.LEFT, space_after=Pt(4)):
    """Add a paragraph with formatting"""
    if len(text_frame.paragraphs) > 0 and text_frame.paragraphs[0].text == '':
        p = text_frame.paragraphs[0]
    else:
        p = text_frame.add_paragraph()
    p.text = text
    p.alignment = align
    p.space_after = space_after
    set_chinese_font(p.runs[0], font_size, bold, color)
    return p

# ============================================================
# SLIDE TEMPLATES
# ============================================================
def title_slide(title, subtitle=""):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = add_bg(s, C['primary'])
    tb = add_textbox(s, Inches(0.5), Inches(2.3), Inches(12.33), Inches(1.8))
    tf = tb.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.text = title; p.alignment = PP_ALIGN.CENTER
    set_chinese_font(p.runs[0], Pt(46), True, C['white'])
    if subtitle:
        sb = add_textbox(s, Inches(0.5), Inches(4.3), Inches(12.33), Inches(1))
        sp = sb.text_frame.paragraphs[0]; sp.text = subtitle; sp.alignment = PP_ALIGN.CENTER
        set_chinese_font(sp.runs[0], Pt(22), False, RGBColor(0xBB, 0xDE, 0xFB))
    return s

def section_slide(title, number="", desc=""):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = add_bg(s, C['dark'])
    if number:
        nb = add_textbox(s, Inches(0.5), Inches(2.6), Inches(12.33), Inches(0.8))
        np_ = nb.text_frame.paragraphs[0]; np_.text = f"PART {number}"
        np_.alignment = PP_ALIGN.CENTER
        set_chinese_font(np_.runs[0], Pt(18), True, C['accent'])
    tb = add_textbox(s, Inches(0.5), Inches(3.2), Inches(12.33), Inches(1.3))
    tp = tb.text_frame; tp.word_wrap = True; tp.paragraphs[0].text = title
    tp.paragraphs[0].alignment = PP_ALIGN.CENTER
    set_chinese_font(tp.paragraphs[0].runs[0], Pt(40), True, C['white'])
    if desc:
        db = add_textbox(s, Inches(1.5), Inches(4.6), Inches(10.33), Inches(1))
        dp = db.text_frame.paragraphs[0]; dp.text = desc; dp.alignment = PP_ALIGN.CENTER
        set_chinese_font(dp.runs[0], Pt(16), False, C['gray'])
    return s

def content_slide(title, fig_num="", has_diagram=True):
    """Content slide with header bar, optional figure number"""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    hb = add_rect(s, 0, 0, prs.slide_width, Inches(1.05), C['primary'])
    t = add_textbox(s, Inches(0.5), Inches(0.22), Inches(11), Inches(0.65))
    tp = t.text_frame.paragraphs[0]; tp.text = title
    set_chinese_font(tp.runs[0], Pt(26), True, C['white'])
    if fig_num:
        fn = add_textbox(s, Inches(11.5), Inches(0.22), Inches(1.3), Inches(0.65))
        fnp = fn.text_frame.paragraphs[0]; fnp.text = f"图 {fig_num}"; fnp.alignment = PP_ALIGN.RIGHT
        set_chinese_font(fnp.runs[0], Pt(14), False, C['primary_light'])
    return s

# ============================================================
# BASIC SHAPE HELPERS
# ============================================================
def add_bg(slide, color):
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid(); bg.fill.fore_color.rgb = color; bg.line.fill.background()
    return bg

def add_rect(slide, left, top, width, height, color):
    r = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    r.fill.solid(); r.fill.fore_color.rgb = color; r.line.fill.background()
    return r

def add_rounded_rect(slide, left, top, width, height, color, radius=Inches(0.08)):
    rr = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    rr.fill.solid(); rr.fill.fore_color.rgb = color; rr.line.color.rgb = color
    return rr

def add_textbox(slide, left, top, width, height):
    return slide.shapes.add_textbox(left, top, width, height)

def add_arrow(slide, left, top, width, height, color=C['dark']):
    arr = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, left, top, width, height)
    arr.fill.solid(); arr.fill.fore_color.rgb = color; arr.line.fill.background()
    return arr

def add_diamond(slide, left, top, width, height, color):
    d = slide.shapes.add_shape(MSO_SHAPE.DIAMOND, left, top, width, height)
    d.fill.solid(); d.fill.fore_color.rgb = color; d.line.fill.background()
    return d

def add_oval(slide, left, top, width, height, color):
    o = slide.shapes.add_shape(MSO_SHAPE.OVAL, left, top, width, height)
    o.fill.solid(); o.fill.fore_color.rgb = color; o.line.fill.background()
    return o

def add_chevron(slide, left, top, width, height, color):
    ch = slide.shapes.add_shape(MSO_SHAPE.CHEVRON, left, top, width, height)
    ch.fill.solid(); ch.fill.fore_color.rgb = color; ch.line.fill.background()
    return ch

def add_pentagon(slide, left, top, width, height, color):
    pg = slide.shapes.add_shape(MSO_SHAPE.PENTAGON, left, top, width, height)
    pg.fill.solid(); pg.fill.fore_color.rgb = color; pg.line.fill.background()
    return pg

def add_hexagon(slide, left, top, width, height, color):
    hx = slide.shapes.add_shape(MSO_SHAPE.HEXAGON, left, top, width, height)
    hx.fill.solid(); hx.fill.fore_color.rgb = color; hx.line.fill.background()
    return hx

# ============================================================
# FIGURE CAPTION SYSTEM
# ============================================================
def next_figure_num():
    FIGURE_COUNTER[0] += 1
    return FIGURE_COUNTER[0]

def add_figure_caption(slide, text, y_pos=Inches(6.85)):
    """Add professional figure caption below diagram area"""
    global FIGURE_COUNTER
    cap_box = add_textbox(slide, Inches(0.4), y_pos, Inches(12.5), Inches(0.45))
    cp = cap_box.text_frame.paragraphs[0]
    cp.text = f"图 {FIGURE_COUNTER[0]}：{text}"
    cp.alignment = PP_ALIGN.CENTER
    set_chinese_font(cp.runs[0], Pt(11), False, C['gray'])

def add_source_note(slide, text, y_pos=Inches(7.15)):
    """Add data source note below caption"""
    sn = add_textbox(slide, Inches(0.4), y_pos, Inches(12.5), Inches(0.3))
    snp = sn.text_frame.paragraphs[0]; snp.text = f"数据来源：{text}"
    snp.alignment = PP_ALIGN.LEFT
    set_chinese_font(snp.runs[0], Pt(9), False, C['gray_light'])

# ============================================================
# CHART DRAWING FUNCTIONS
# ============================================================

def draw_bar_chart(slide, data, x, y, w, h, title="", max_val=None,
                    bar_color=None, show_values=True, horizontal=False,
                    label_color=C['dark']):
    """Draw a professional bar chart using shapes"""
    n = len(data)
    if max_val is None:
        max_val = max(d[1] for d in data) * 1.15
    
    # Title
    if title:
        tt = add_textbox(slide, x, y - Inches(0.35), w, Inches(0.3))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, label_color)
    
    if not horizontal:
        bar_w = (w - Inches(0.5)) / n * 0.65
        gap = (w - Inches(0.5)) / n * 0.35
        base_y = y + h
        
        for i, (label, value) in enumerate(data):
            bx = x + Inches(0.25) + i * (bar_w + gap)
            bar_h = (value / max_val) * (h - Inches(0.2)) if max_val > 0 else 0
            by = base_y - bar_h
            
            # Bar with gradient effect (darker at bottom)
            bc = bar_color or CHART_COLORS[i % len(CHART_COLORS)]
            bar = add_rect(slide, bx, by, bar_w, bar_h, bc)
            
            # Value on top of bar
            if show_values:
                vt = add_textbox(slide, bx, by - Inches(0.22), bar_w, Inches(0.2))
                vtp = vt.text_frame.paragraphs[0]
                vtp.text = str(value); vtp.alignment = PP_ALIGN.CENTER
                set_chinese_font(vtp.runs[0], Pt(9), True, label_color)
            
            # Label below bar
            lt = add_textbox(slide, bx, base_y + Inches(0.03), bar_w, Inches(0.35))
            ltp = lt.text_frame.paragraphs[0]; ltp.text = str(label)
            ltp.alignment = PP_ALIGN.CENTER
            set_chinese_font(ltp.runs[0], Pt(9), False, label_color)
        
        # Axis line
        add_rect(slide, x, base_y, w, Inches(1.5), C['gray_light'])
    else:
        # Horizontal bars
        bar_h = (h - Inches(0.3)) / n * 0.65
        gap = (h - Inches(0.3)) / n * 0.35
        base_x = x
        
        for i, (label, value) in enumerate(data):
            by = y + Inches(0.15) + i * (bar_h + gap)
            bar_w_val = (value / max_val) * (w - Inches(1.5)) if max_val > 0 else 0
            
            bc = bar_color or CHART_COLORS[i % len(CHART_COLORS)]
            bar = add_rect(slide, base_x, by, bar_w_val, bar_h, bc)
            
            if show_values:
                vt = add_textbox(slide, base_x + bar_w_val + Inches(0.08), by, Inches(0.6), bar_h)
                vtp = vt.text_frame.paragraphs[0]
                vtp.text = str(value); vtp.alignment = PP_ALIGN.LEFT
                set_chinese_font(vtp.runs[0], Pt(10), True, bc)
            
            lt = add_textbox(slide, x - Inches(0.02), by, Inches(1.45), bar_h)
            ltp = lt.text_frame.paragraphs[0]; ltp.text = str(label)
            ltp.alignment = PP_ALIGN.RIGHT
            set_chinese_font(ltp.runs[0], Pt(10), False, label_color)
        
        add_rect(slide, base_x, y, Inches(1.5), h, C['gray_light'])

def draw_grouped_bar_chart(slide, groups, x, y, w, h, title="",
                           labels=None, show_legend=True):
    """Draw grouped/clustered bar chart"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.32), w, Inches(0.28))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    n_groups = len(groups)
    n_bars = len(groups[0]) if groups else 0
    max_val = max(max(g) for g in groups) * 1.2 if groups else 1
    
    group_w = w / n_groups
    bar_w = group_w * 0.6 / n_bars
    base_y = y + h
    
    for gi, group in enumerate(groups):
        gx = x + gi * group_w + group_w * 0.1
        for bi, val in enumerate(group):
            bx = gx + bi * bar_w
            bh = (val / max_val) * (h - Inches(0.15)) if max_val > 0 else 0
            by = base_y - bh
            bar = add_rect(slide, bx, by, bar_w * 0.85, bh, CHART_COLORS[bi % len(CHART_COLORS)])
            
            vt = add_textbox(slide, bx, by - Inches(0.18), bar_w * 0.85, Inches(0.16))
            vp = vt.text_frame.paragraphs[0]; vp.text = str(val); vp.alignment = PP_ALIGN.CENTER
            set_chinese_font(vp.runs[0], Pt(8), False, CHART_COLORS[bi % len(CHART_COLORS)])
        
        if labels:
            lt = add_textbox(slide, gx, base_y + Inches(0.02), group_w * 0.8, Inches(0.28))
            lp = lt.text_frame.paragraphs[0]; lp.text = labels[gi]; lp.alignment = PP_ALIGN.CENTER
            set_chinese_font(lp.runs[0], Pt(9), False, C['gray'])
    
    # Axis
    add_rect(slide, x, base_y, w, Inches(1.2), C['gray_light'])
    
    # Legend
    if show_legend and n_bars <= 4:
        legend_items = ['UX', 'Performance', 'Feature', 'Journey'][:n_bars]
        lw = Inches(0.25); lh = Inches(0.18)
        lx = x + w - n_bars * (lw + Inches(0.3))
        for li, item in enumerate(legend_items):
            lc = add_rect(slide, lx + li * (lw + Inches(0.3)), y - Inches(0.55), lw, lh, CHART_COLORS[li])
            llt = add_textbox(slide, lx + li*(lw+Inches(0.3)) + lw + Inches(0.04), y-Inches(0.58), Inches(0.8), lh)
            llp = llt.text_frame.paragraphs[0]; llp.text = item
            set_chinese_font(llp.runs[0], Pt(8), False, C['dark'])

def draw_horizontal_progress_bars(slide, items, x, y, w, h, title="",
                                     colors=None, max_val=None):
    """Draw horizontal progress/comparison bars"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.28))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    n = len(items)
    item_h = h / n
    if max_val is None:
        max_val = max(itm[1] for itm in items) * 1.1
    
    for i, item in enumerate(items):
        label = item[0]
        current = item[1]
        target = item[2] if len(item) > 2 else None
        annotation = item[3] if len(item) > 3 else ""
        iy = y + i * item_h
        # Label
        lt = add_textbox(slide, x, iy + Inches(0.02), Inches(2.2), item_h - Inches(0.04))
        lp = lt.text_frame.paragraphs[0]; lp.text = label
        set_chinese_font(lp.runs[0], Pt(10), False, C['dark'])
        if annotation:
            at = add_textbox(slide, x + Inches(2.2), iy + Inches(0.02), Inches(1.1), item_h - Inches(0.04))
            ap = at.text_frame.paragraphs[0]; ap.text = annotation
            set_chinese_font(ap.runs[0], Pt(8), True, colors[i % len(colors)] if colors else C['gray'])
        
        # Background track
        tw = w - Inches(2.6)
        track = add_rounded_rect(slide, x + Inches(2.4), iy + Inches(0.08), tw, item_h - Inches(0.16), C['light_gray'])
        
        # Current value bar
        cw = (current / max_val) * tw if max_val > 0 else 0
        cc = colors[i % len(colors)] if colors else CHART_COLORS[i % len(CHART_COLORS)]
        cbar = add_rounded_rect(slide, x + Inches(2.4), iy + Inches(0.08), cw, item_h - Inches(0.16), cc)
        
        # Current value text
        cvt = add_textbox(slide, x + Inches(2.4) + cw + Inches(0.06), iy + Inches(0.02), Inches(0.6), item_h - Inches(0.04))
        cvp = cvt.text_frame.paragraphs[0]; cvp.text = str(current); cvp.alignment = PP_ALIGN.LEFT
        set_chinese_font(cvp.runs[0], Pt(9), True, cc)
        
        # Target marker (dashed line concept - shown as thin bar)
        if target:
            tgt_x = x + Inches(2.4) + (target / max_val) * tw if max_val > 0 else 0
            tm = add_rect(slide, tgt_x, iy + item_h/2 - Inches(0.01), Inches(0.02), Inches(0.02), C['red'])

def draw_pie_chart_simple(slide, data, cx, cy, radius, title=""):
    """Draw simplified donut/pie chart using shapes (approximation with segments)"""
    if title:
        tt = add_textbox(slide, cx - radius, cy - radius - Inches(0.4), radius*2, Inches(0.3))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title; ttp.alignment = PP_ALIGN.CENTER
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    total = sum(d[1] for d in data)
    start_angle = 0
    
    # Draw segments as colored arcs (approximated with chevons/wedges)
    # Using concentric ring approach for cleaner look
    inner_r = radius * 0.55
    outer_r = radius * 0.95
    
    for i, item in enumerate(data):
        label = item[0]
        value = item[1]
        pct = value / total if total > 0 else 0
        angle_span = pct * 360
        
        # Color segment (represented as arc approximation using rounded rect in sector position)
        mid_angle = math.radians(start_angle + angle_span / 2)
        seg_x = cx + math.cos(mid_angle) * ((inner_r + outer_r) / 2)
        seg_y = cy - math.sin(mid_angle) * ((inner_r + outer_r) / 2)
        
        color = CHART_COLORS[i % len(CHART_COLORS)]
        # Draw segment indicator dot
        dot_r = radius * 0.38
        dot_x = cx + math.cos(mid_angle) * dot_r
        dot_y = cy - math.sin(mid_angle) * dot_r
        dot = add_oval(slide, dot_x - Inches(0.12), dot_y - Inches(0.12), Inches(0.24), Inches(0.24), color)
        
        # Percentage label inside
        if pct >= 0.08:
            lbl_x = cx + math.cos(mid_angle) * radius * 0.75
            lbl_y = cy - math.sin(mid_angle) * radius * 0.75
            lt = add_textbox(slide, lbl_x - Inches(0.3), lbl_y - Inches(0.12), Inches(0.6), Inches(0.24))
            lp = lt.text_frame.paragraphs[0]; lp.text = f"{int(pct*100)}%"
            lp.alignment = PP_ALIGN.CENTER
            set_chinese_font(lp.runs[0], Pt(9), True, C['white'])
        
        start_angle += angle_span
    
    # Center circle (donut hole)
    center = add_oval(slide, cx-inner_r, cy-inner_r, inner_r*2, inner_r*2, C['white'])
    
    # Center text
    ct = add_textbox(slide, cx-Inches(0.6), cy-Inches(0.25), Inches(1.2), Inches(0.5))
    cp = ct.text_frame.paragraphs[0]; cp.text = f"{total}项"; cp.alignment = PP_ALIGN.CENTER
    set_chinese_font(cp.runs[0], Pt(20), True, C['dark'])
    ct2 = add_textbox(slide, cx-Inches(0.6), cy+Inches(0.15), Inches(1.2), Inches(0.3))
    cp2 = ct2.text_frame.paragraphs[0]; cp2.text = "已识别问题"; cp2.alignment = PP_ALIGN.CENTER
    set_chinese_font(cp2.runs[0], Pt(9), False, C['gray'])
    
    # Legend
    ly_start = cy + radius + Inches(0.15)
    for i, item in enumerate(data):
        label = item[0]
        value = item[1]
        lc_x = cx - radius + (i % 2) * (radius * 1.1)
        lc_y = ly_start + (i // 2) * Inches(0.28)
        lc = add_rect(slide, lc_x, lc_y, Inches(0.15), Inches(0.15), CHART_COLORS[i % len(CHART_COLORS)])
        llt = add_textbox(slide, lc_x + Inches(0.2), lc_y - Inches(0.02), Inches(1.5), Inches(0.2))
        llp = llt.text_frame.paragraphs[0]; llp.text = f"{label} ({value})"
        set_chinese_font(llp.runs[0], Pt(9), False, C['dark'])

def draw_waterfall_chart(slide, stages, x, y, w, h, title=""):
    """Draw waterfall chart showing cumulative changes"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.32), w, Inches(0.28))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    n = len(stages)
    step_w = w / (n + 1)
    numeric_vals = [s[1] for s in stages if isinstance(s[1], (int, float))]
    max_abs = max(abs(v) for v in numeric_vals) * 1.2 if numeric_vals else 1
    base_y = y + h * 0.85  # Zero line position
    
    cumul = 0
    for i, (name, value) in enumerate(stages):
        sx = x + step_w * (i + 0.5)
        old_cuml = cumul
        if value != 'total':
            cumul += value
        else:
            cumul = old_cuml  # Keep same for total bar
        
        bar_h = abs(cumul - old_cuml) / max_abs * (h * 0.7) if max_abs > 0 else 0
        
        if value == 'total' or isinstance(value, str):
            color = C['primary']
            by = base_y - (old_cuml / max_abs) * (h * 0.7) if max_abs > 0 else base_y
        elif value >= 0:
            color = C['green']
            by = base_y - (cumul / max_abs) * (h * 0.7) if max_abs > 0 else base_y
        else:
            color = C['red']
            by = base_y - (cumul / max_abs) * (h * 0.7) if max_abs > 0 else base_y
        
        bar = add_rect(slide, sx, by, step_w * 0.6, bar_h, color)
        
        # Label
        lt = add_textbox(slide, sx, base_y + Inches(0.03), step_w * 0.6, Inches(0.25))
        lp = lt.text_frame.paragraphs[0]; lp.text = name; lp.alignment = PP_ALIGN.CENTER
        set_chinese_font(lp.runs[0], Pt(8), False, C['dark'])
        
        # Value on bar
        val_str = str(int(cumul)) if not isinstance(value, str) else str(old_cuml)
        vt = add_textbox(slide, sx, by - Inches(0.2), step_w * 0.6, Inches(0.18))
        vp = vt.text_frame.paragraphs[0]; vp.text = val_str; vp.alignment = PP_ALIGN.CENTER
        set_chinese_font(vp.runs[0], Pt(8), True, color)
    
    # Zero axis line
    add_rect(slide, x, base_y, w, Inches(1.5), C['gray'])

# ============================================================
# FLOWCHART & DIAGRAM FUNCTIONS
# ============================================================

def draw_flowchart_basic(slide, steps, x, y, w, h, title="",
                          connector_color=C['gray']):
    """Draw basic vertical/horizontal flowchart with boxes and arrows"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.32), w, Inches(0.28))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    n = len(steps)
    box_w = min(Inches(2.2), w * 0.4)
    box_h = min(h / (n * 1.8), Inches(0.55))
    gap = (h - n * box_h) / (n + 1)
    
    for i, (step_name, step_desc, step_type) in enumerate(steps):
        sy = y + gap + i * (box_h + gap)
        sx = x + (w - box_w) / 2
        
        # Choose shape based on type
        if step_type == 'start':
            shape = add_rounded_rect(slide, sx, sy, box_w, box_h, C['green'])
        elif step_type == 'end':
            shape = add_rounded_rect(slide, sx, sy, box_w, box_h, C['red'])
        elif step_type == 'decision':
            shape = add_diamond(slide, sx, sy + Inches(0.05), box_w, box_h - Inches(0.1), C['accent'])
        elif step_type == 'process':
            shape = add_rect(slide, sx, sy, box_w, box_h, C['blue'])
        elif step_type == 'data':
            shape = add_pentagon(slide, sx, sy, box_w, box_h, C['purple'])
        else:
            shape = add_rounded_rect(slide, sx, sy, box_w, box_h, C['primary'])
        
        # Step name text
        nt = add_textbox(slide, sx, sy + Inches(0.03), box_w, box_h * 0.45)
        np_ = nt.text_frame; np_.word_wrap = True
        npp = np_.paragraphs[0]; npp.text = step_name; npp.alignment = PP_ALIGN.CENTER
        set_chinese_font(npp.runs[0], Pt(11), True, C['white'])
        
        # Description
        if step_desc and step_type != 'decision':
            dt = add_textbox(slide, sx, sy + box_h * 0.48, box_w, box_h * 0.45)
            dp = dt.text_frame; dp.word_wrap = True
            dpp = dp.paragraphs[0]; dpp.text = step_desc; dpp.alignment = PP_ALIGN.CENTER
            set_chinese_font(dpp.runs[0], Pt(8), False, C['white'])
        
        # Arrow to next step
        if i < n - 1:
            ay = sy + box_h + Inches(0.02)
            ax = sx + box_w / 2 - Inches(0.06)
            arrow = add_arrow(slide, ax, ay, Inches(0.12), gap - Inches(0.04), connector_color)
    
    return steps

def draw_user_journey_map(slide, journey_steps, pain_points, x, y, w, h):
    """Draw user journey map with pain point indicators"""
    # Title
    jt = add_textbox(slide, x, y - Inches(0.28), w, Inches(0.26))
    jtp = jt.text_frame.paragraphs[0]; jtp.text = "用户旅程地图（含痛点标注）"
    set_chinese_font(jtp.runs[0], Pt(13), True, C['dark'])
    
    n = len(journey_steps)
    step_w = (w - Inches(0.4)) / n
    main_line_y = y + h * 0.45
    
    # Main timeline line
    tl = add_rect(slide, x + Inches(0.1), main_line_y, w - Inches(0.2), Inches(0.04), C['primary_dark'])
    
    # Start circle
    sc = add_oval(slide, x - Inches(0.06), main_line_y - Inches(0.08), Inches(0.2), Inches(0.2), C['green'])
    
    # End circle
    ec = add_oval(slide, x + w - Inches(0.14), main_line_y - Inches(0.08), Inches(0.2), Inches(0.2), C['red'])
    
    for i, (step_name, duration, has_pain) in enumerate(journey_steps):
        sx = x + Inches(0.2) + i * step_w
        
        # Step node
        nc = C['red'] if has_pain else C['primary']
        node = add_hexagon(slide, sx + step_w/2 - Inches(0.15), main_line_y - Inches(0.15), Inches(0.3), Inches(0.3), nc)
        
        # Step number
        num_t = add_textbox(slide, sx + step_w/2 - Inches(0.15), main_line_y - Inches(0.12), Inches(0.3), Inches(0.3))
        nump = num_t.text_frame.paragraphs[0]; nump.text = str(i+1); nump.alignment = PP_ALIGN.CENTER
        set_chinese_font(nump.runs[0], Pt(10), True, C['white'])
        
        # Step name above
        nt = add_textbox(slide, sx, main_line_y + Inches(0.2), step_w, Inches(0.35))
        ntp = nt.text_frame; ntp.word_wrap = True; npp = ntp.paragraphs[0]; npp.text = step_name
        npp.alignment = PP_ALIGN.CENTER
        set_chinese_font(npp.runs[0], Pt(10), True, C['dark'])
        
        # Duration below
        dt = add_textbox(slide, sx, main_line_y + Inches(0.52), step_w, Inches(0.25))
        dtp = dt.text_frame.paragraphs[0]; dtp.text = duration; dtp.alignment = PP_ALIGN.CENTER
        set_chinese_font(dtp.runs[0], Pt(9), False, C['gray'])
        
        # Pain point indicator
        if has_pain:
            pp = add_chevron(slide, sx + step_w/2 - Inches(0.1), main_line_y - Inches(0.45), Inches(0.2), Inches(0.18), C['red'])
            pt = add_textbox(slide, sx + step_w/2 - Inches(0.25), main_line_y - Inches(0.62), Inches(0.5), Inches(0.18))
            ptp = pt.text_frame.paragraphs[0]; ptp.text = "痛点!"; ptp.alignment = PP_ALIGN.CENTER
            set_chinese_font(ptp.runs[0], Pt(8), True, C['red'])
    
    # Legend
    lg = add_textbox(slide, x, y + h - Inches(0.25), w, Inches(0.2))
    lgp = lg.text_frame.paragraphs[0]
    lgp.text = "● 红色节点 = 存在痛点的环节 | 步骤编号 = 操作顺序 | 时间线 = 用户流程走向"
    set_chinese_font(lgp.runs[0], Pt(9), False, C['gray'])

def draw_quadrant_chart(slide, points, x, y, w, h, title="",
                         xlabel="", ylabel=""):
    """Draw four-quadrant analysis chart"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.26))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    # Quadrant backgrounds
    q1 = add_rounded_rect(slide, x+w/2, y, w/2, h/2, RGBColor(0xE8, 0xF5, 0xE9))   # Top-right: Recommended
    q2 = add_rounded_rect(slide, x, y, w/2, h/2, RGBColor(0xFF, 0xEB, 0xEE))     # Top-left: Strategic
    q3 = add_rounded_rect(slide, x, y+h/2, w/2, h/2, RGBColor(0xFF, 0xF3, 0xE0))  # Bottom-left: Quick Wins
    q4 = add_rounded_rect(slide, x+w/2, y+h/2, w/2, h/2, RGBColor(0xFC, 0xE4, 0xEC)) # Bottom-right: Deprioritize
    
    # Axis lines
    add_rect(slide, x+w/2-Inches(0.01), y, Inches(0.02), h, C['gray'])
    add_rect(slide, x, y+h/2-Inches(0.01), w, Inches(0.02), C['gray'])
    
    # Labels
    qt1 = add_textbox(slide, x+w/2+Inches(0.08), y+Inches(0.05), w/2-Inches(0.1), Inches(0.25))
    qt1p = qt1.text_frame.paragraphs[0]; qt1p.text = "推荐区域（高价值+低难度）"; qt1p.alignment = PP_ALIGN.CENTER
    set_chinese_font(qt1p.runs[0], Pt(9), True, C['green'])
    
    qt2 = add_textbox(slide, x+Inches(0.08), y+Inches(0.05), w/2-Inches(0.1), Inches(0.25))
    qt2p = qt2.text_frame.paragraphs[0]; qt2p.text = "战略投入"; qt2p.alignment = PP_ALIGN.CENTER
    set_chinese_font(qt2p.runs[0], Pt(9), False, C['purple'])
    
    qt3 = add_textbox(slide, x+Inches(0.08), y+h/2+Inches(0.05), w/2-Inches(0.1), Inches(0.25))
    qt3p = qt3.text_frame.paragraphs[0]; qt3p.text = "快速见效"; qt3p.alignment = PP_ALIGN.CENTER
    set_chinese_font(qt3p.runs[0], Pt(9), False, C['orange'])
    
    qt4 = add_textbox(slide, x+w/2+Inches(0.08), y+h/2+Inches(0.05), w/2-Inches(0.1), Inches(0.25))
    qt4p = qt4.text_frame.paragraphs[0]; qt4p.text = "低优先级"; qt4p.alignment = PP_ALIGN.CENTER
    set_chinese_font(qt4p.runs[0], Pt(9), False, C['gray'])
    
    # X/Y axis labels
    if xlabel:
        xl = add_textbox(slide, x+w/2-Inches(0.5), y+h-Inches(0.02), Inches(1), Inches(0.2))
        xlp = xl.text_frame.paragraphs[0]; xlp.text = xlabel; xlp.alignment = PP_ALIGN.CENTER
        set_chinese_font(xlp.runs[0], Pt(10), False, C['gray'])
    if ylabel:
        yl = add_textbox(slide, x-Inches(0.02), y+h/2-Inches(0.3), Inches(0.2), Inches(0.6))
        ylp = yl.text_frame.paragraphs[0]; ylp.text = ylabel; ylp.alignment = PP_ALIGN.CENTER
        set_chinese_font(ylp.runs[0], Pt(10), False, C['gray'])
    
    # Plot points
    for name, px, py, size, color, dim in points:
        px_pos = x + (px / 10) * w
        py_pos = y + h - (py / 10) * h
        ps = Inches(size * 0.15) if size < 30 else Inches(0.45)
        dot = add_oval(slide, px_pos-ps/2, py_pos-ps/2, ps, ps, color or C['primary'])
        
        # Point label
        lt = add_textbox(slide, px_pos+ps/2+Inches(0.03), py_pos-ps/3, Inches(1.5), Inches(0.35))
        lt.text_frame.word_wrap = True
        ltp = lt.text_frame.paragraphs[0]; ltp.text = name
        set_chinese_font(ltp.runs[0], Pt(9), True, color or C['dark'])

def draw_funnel_diagram(slide, stages, x, y, w, h, title=""):
    """Draw funnel diagram showing filtering process"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.26))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    n_stages = len(stages)
    stage_h = h / n_stages * 0.82
    gap = h / n_stages * 0.18
    
    colors = [C['blue'], C['primary'], C['secondary'], C['accent']]
    
    for i, (stage_name, count, pct) in enumerate(stages):
        sy = y + i * (stage_h + gap)
        shrink = i * (w * 0.12 / n_stages)
        sw = w - shrink
        sx = x + shrink / 2
        
        color = colors[i % len(colors)]
        
        # Funnel segment (trapezoid approximated with rect + side triangles)
        seg = add_rounded_rect(slide, sx, sy, sw, stage_h, color)
        
        # Stage info
        nt = add_textbox(slide, sx + Inches(0.1), sy + Inches(0.05), sw - Inches(0.2), stage_h * 0.5)
        np_ = nt.text_frame; np_.word_wrap = True
        npp = np_.paragraphs[0]; npp.text = stage_name
        set_chinese_font(npp.runs[0], Pt(12), True, C['white'])
        
        # Count and percentage
        ct = add_textbox(slide, sx + Inches(0.1), sy + stage_h * 0.5, sw - Inches(0.2), stage_h * 0.45)
        cpp = ct.text_frame.paragraphs[0]
        cpp.text = f"{count} 项 ({pct})"; cpp.alignment = PP_ALIGN.CENTER
        set_chinese_font(cpp.runs[0], Pt(11), False, C['white'])
        
        # Arrow down between stages
        if i < n_stages - 1:
            ay = sy + stage_h + Inches(0.01)
            ax = sx + sw/2 - Inches(0.05)
            arr = add_arrow(slide, ax, ay, Inches(0.1), gap - Inches(0.02), C['gray'])

def draw_timeline_gantt(slide, tasks, x, y, w, h, title="",
                        show_milestones=True):
    """Draw Gantt-style timeline"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.26))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    # Day headers (Day 1-5)
    days = ["Day 1", "Day 2", "Day 3", "Day 4", "Day 5"]
    day_w = w * 0.7 / len(days)
    label_w = w * 0.28
    
    # Header row
    hdr = add_rect(slide, x, y, w, Inches(0.35), C['dark'])
    for di, day in enumerate(days):
        dh = add_rect(slide, x + label_w + di*day_w, y, day_w, Inches(0.35), C['primary_dark'])
        dt = add_textbox(slide, x + label_w + di*day_w, y, day_w, Inches(0.35))
        dtp = dt.text_frame.paragraphs[0]; dtp.text = day; dtp.alignment = PP_ALIGN.CENTER
        set_chinese_font(dtp.runs[0], Pt(9), True, C['white'])
    
    task_h = (h - Inches(0.35)) / len(tasks) * 0.85
    task_gap = (h - Inches(0.35)) / len(tasks) * 0.15
    
    phase_colors = {
        'Phase 1': C['green'],
        'Phase 2': C['blue'],
        'Phase 3': C['purple'],
    }
    
    for ti, (task_name, phase, start_day, duration, deps) in enumerate(tasks):
        ty = y + Inches(0.35) + ti * (task_h + task_gap)
        
        # Task label
        lt = add_textbox(slide, x, ty, label_w - Inches(0.05), task_h)
        ltp = lt.text_frame; ltp.word_wrap = True
        lpp = ltp.paragraphs[0]; lpp.text = task_name
        set_chinese_font(lpp.runs[0], Pt(9), False, C['dark'])
        
        # Task bar
        bar_x = x + label_w + (start_day - 1) * day_w
        bar_w_val = duration * day_w
        pc = phase_colors.get(phase, C['primary'])
        bar = add_rounded_rect(slide, bar_x, ty + Inches(0.08), bar_w_val, task_h - Inches(0.16), pc)
        
        # Task name on bar (if wide enough)
        if bar_w_val > Inches(0.8):
            bt = add_textbox(slide, bar_x + Inches(0.05), ty + Inches(0.08), bar_w_val - Inches(0.1), task_h - Inches(0.16))
            btp = bt.text_frame.paragraphs[0]; btp.text = task_name[:8]+"..."; btp.alignment = PP_ALIGN.CENTER
            set_chinese_font(btp.runs[0], Pt(8), False, C['white'])
    
    # Milestone markers
    if show_milestones:
        milestones = [
            ("M1", 1, "Quick Wins"),
            ("M2", 4, "Core Features"),
            ("M3", 5, "Production Ready"),
        ]
        for mi, (ms_name, ms_day, ms_desc) in enumerate(milestones):
            mx = x + label_w + ms_day * day_w - day_w/2
            my = y + h + Inches(0.05)
            md = add_diamond(slide, mx, my, Inches(0.18), Inches(0.18), C['accent'])
            mlt = add_textbox(slide, mx - Inches(0.4), my + Inches(0.18), Inches(0.98), Inches(0.22))
            mlp = mlt.text_frame.paragraphs[0]; mlp.text = f"{ms_name}: {ms_desc}"
            set_chinese_font(mlp.runs[0], Pt(8), False, C['accent'])

def draw_comparison_before_after(slide, before_items, after_items, x, y, w, h,
                                   title=""):
    """Draw side-by-side Before vs After comparison diagram"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.26))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    half_w = (w - Inches(0.6)) / 2
    
    # BEFORE panel (left - red tinted)
    bf = add_rounded_rect(slide, x, y, half_w, h, RGBColor(0xFF, 0xEB, 0xEE))
    bft = add_textbox(slide, x, y, half_w, Inches(0.35))
    bftp = bft.text_frame.paragraphs[0]; bftp.text = "❌ BEFORE（当前缺陷）"; bftp.alignment = PP_ALIGN.CENTER
    set_chinese_font(bftp.runs[0], Pt(14), True, C['red'])
    
    # BEFORE content
    by_start = y + Inches(0.45)
    for bi, item in enumerate(before_items):
        by = by_start + bi * (h - Inches(0.5)) / len(before_items)
        blt = add_textbox(slide, x + Inches(0.1), by, half_w - Inches(0.2), Inches(0.35))
        bltp = blt.text_frame; bltp.word_wrap = True
        blpp = bltp.paragraphs[0]; blpp.text = f"✗ {item}"
        set_chinese_font(blpp.runs[0], Pt(10), False, C['red'])
    
    # AFTER panel (right - green tinted)
    af_x = x + half_w + Inches(0.6)
    af = add_rounded_rect(slide, af_x, y, half_w, h, RGBColor(0xE8, 0xF5, 0xE9))
    aft = add_textbox(slide, af_x, y, half_w, Inches(0.35))
    aftp = aft.text_frame.paragraphs[0]; aftp.text = "✅ AFTER（优化后）"; aftp.alignment = PP_ALIGN.CENTER
    set_chinese_font(aftp.runs[0], Pt(14), True, C['green'])
    
    # AFTER content
    for ai, item in enumerate(after_items):
        ay = by_start + ai * (h - Inches(0.5)) / len(after_items)
        alt = add_textbox(slide, af_x + Inches(0.1), ay, half_w - Inches(0.2), Inches(0.35))
        altp = alt.text_frame; altp.word_wrap = True
        alpp = altp.paragraphs[0]; alpp.text = f"✔ {item}"
        set_chinese_font(alpp.runs[0], Pt(10), False, C['green'])
    
    # Center arrow
    arr_x = x + half_w + Inches(0.15)
    arr_y = y + h/2 - Inches(0.15)
    arrow = add_arrow(slide, arr_x, arr_y, Inches(0.3), Inches(0.3), C['primary'])

def draw_architecture_diagram(slide, layers, x, y, w, h, title=""):
    """Draw layered architecture/data flow diagram"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.26))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    n_layers = len(layers)
    layer_h = h / n_layers * 0.8
    gap = h / n_layers * 0.2
    
    layer_colors = [C['blue'], C['secondary'], C['purple'], C['teal']]
    
    for li, (layer_name, components) in enumerate(layers):
        ly = y + li * (layer_h + gap)
        lc = layer_colors[li % len(layer_colors)]
        
        # Layer background
        lb = add_rounded_rect(slide, x, ly, w, layer_h, lc)
        
        # Layer name (left side)
        lnt = add_textbox(slide, x + Inches(0.08), ly + layer_h/2 - Inches(0.15), Inches(1.5), Inches(0.3))
        ln_p = lnt.text_frame.paragraphs[0]; ln_p.text = layer_name
        set_chinese_font(ln_p.runs[0], Pt(11), True, C['white'])
        
        # Components (right side)
        comp_w = (w - Inches(1.8)) / len(components)
        for ci, comp in enumerate(components):
            cx = x + Inches(1.7) + ci * comp_w
            cb = add_rounded_rect(slide, cx, ly + Inches(0.08), comp_w - Inches(0.06), layer_h - Inches(0.16), C['white'])
            cb.shadow.inherit = False
            
            ct = add_textbox(slide, cx, ly + Inches(0.08), comp_w - Inches(0.06), layer_h - Inches(0.16))
            ctp = ct.text_frame; ctp.word_wrap = True
            ctp.paragraphs[0].text = comp; ctp.paragraphs[0].alignment = PP_ALIGN.CENTER
            set_chinese_font(ctp.paragraphs[0].runs[0], Pt(9), False, C['dark'])
        
        # Down arrow between layers
        if li < n_layers - 1:
            ay = ly + layer_h + Inches(0.01)
            arr = add_arrow(slide, x + w/2 - Inches(0.06), ay, Inches(0.12), gap - Inches(0.02), C['gray'])

def draw_kpi_dashboard(slide, kpis, x, y, w, h, title=""):
    """Draw enhanced KPI dashboard with icons and trend indicators"""
    if title:
        tt = add_textbox(slide, x, y - Inches(0.3), w, Inches(0.26))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    cols = min(3, len(kpis))
    rows = (len(kpis) + cols - 1) // cols
    card_w = (w - Inches(0.3)) / cols - Inches(0.15)
    card_h = (h - Inches(0.1)) / rows - Inches(0.15)
    
    kpi_colors = [C['b'], C['gr'], C['pu'], C['o'], C['r'], C['s']]
    
    for idx, (label, value, sub, trend) in enumerate(kpis):
        col = idx % cols
        row = idx // cols
        cx = x + col * (card_w + Inches(0.15))
        cy = y + row * (card_h + Inches(0.15))
        
        kc = kpi_colors[idx % len(kpi_colors)]
        
        # Card background
        card = add_rounded_rect(slide, cx, cy, card_w, card_h, C['white'])
        card.line.color.rgb = kc; card.line.width = Pt(1.5)
        
        # Colored top accent strip
        strip = add_rect(slide, cx, cy, card_w, Inches(0.06), kc)
        
        # KPI label
        lt = add_textbox(slide, cx + Inches(0.08), cy + Inches(0.12), card_w - Inches(0.16), Inches(0.28))
        lp = lt.text_frame.paragraphs[0]; lp.text = label
        set_chinese_font(lp.runs[0], Pt(11), True, kc)
        
        # KPI value (large)
        vt = add_textbox(slide, cx + Inches(0.08), cy + Inches(0.38), card_w - Inches(0.16), Inches(0.5))
        vp = vt.text_frame.paragraphs[0]; vp.text = value; vp.alignment = PP_ALIGN.CENTER
        set_chinese_font(vp.runs[0], Pt(26), True, kc)
        
        # Subtitle
        if sub:
            st = add_textbox(slide, cx + Inches(0.08), cy + card_h - Inches(0.28), card_w - Inches(0.16), Inches(0.22))
            sp = st.text_frame.paragraphs[0]; sp.text = sub; sp.alignment = PP_ALIGN.CENTER
            set_chinese_font(sp.runs[0], Pt(9), False, C['g'])
        
        # Trend indicator
        if trend:
            ti = add_textbox(slide, cx + card_w - Inches(0.35), cy + Inches(0.12), Inches(0.28), Inches(0.22))
            tip = ti.text_frame.paragraphs[0]; tip.text = trend; tip.alignment = PP_ALIGN.CENTER
            trend_color = C['gr'] if '↑' in trend else (C['r'] if '↓' in trend else C['g'])
            set_chinese_font(tip.runs[0], Pt(14), True, trend_color)

def draw_radar_concept(slide, dimensions, scores, x, y, size, title=""):
    """Draw radar/spider chart concept using shapes"""
    if title:
        tt = add_textbox(slide, x-size-Inches(0.1), y-size-Inches(0.4), size*2, Inches(0.28))
        ttp = tt.text_frame.paragraphs[0]; ttp.text = title; ttp.alignment = PP_ALIGN.CENTER
        set_chinese_font(ttp.runs[0], Pt(13), True, C['dark'])
    
    center_x = x + size
    center_y = y + size
    n_dims = len(dimensions)
    angle_step = 2 * math.pi / n_dims
    radius = size * 0.75
    
    # Web grid (background)
    for level in range(1, 6):
        lr = radius * level / 5
        pts = []
        for i in range(n_dims):
            a = angle_step * i - math.pi/2
            pts.append((center_x + lr*math.cos(a), center_y - lr*math.sin(a)))
        # Draw polygon approximated with connected dots
        for i in range(n_dims):
            next_i = (i+1) % n_dims
            dx = pts[next_i][0] - pts[i][0]
            dy = pts[next_i][1] - pts[i][1]
            dist = math.sqrt(dx*dx + dy*dy)
            if dist > 0.05:
                dot = add_oval(slide, pts[i][0]-Inches(0.02), pts[i][1]-Inches(0.02), Inches(0.04), Inches(0.04), C['light_gray'])
    
    # Axes from center to each dimension
    for i in range(n_dims):
        a = angle_step * i - math.pi/2
        ex = center_x + radius * math.cos(a)
        ey = center_y - radius * math.sin(a)
        # Axis line
        aline = add_rect(slide, center_x-Inches(0.01), center_y-Inches(0.01), 
                          ex-center_x+Inches(0.02), ey-center_y+Inches(0.02), C['gray_light'])
        
        # Dimension label
        lx = center_x + (radius+Inches(0.15))*math.cos(a)
        ly = center_y - (radius+Inches(0.15))*math.sin(a)
        lt = add_textbox(slide, lx-Inches(0.3), ly-Inches(0.1), Inches(0.6), Inches(0.2))
        lp = lt.text_frame.paragraphs[0]; lp.text = dimensions[i]; lp.alignment = PP_ALIGN.CENTER
        set_chinese_font(lp.runs[0], Pt(8), False, C['dark'])
        
        # Score point
        score_r = radius * scores[i] / 10
        sx = center_x + score_r * math.cos(a)
        sy = center_y - score_r * math.sin(a)
        dot = add_oval(slide, sx-Inches(0.06), sy-Inches(0.06), Inches(0.12), Inches(0.12), CHART_COLORS[i % len(CHART_COLORS)])
    
    # Center point
    cdot = add_oval(slide, center_x-Inches(0.04), center_y-Inches(0.04), Inches(0.08), Inches(0.08), C['dark'])

# ============================================================
# CONTENT SLIDE HELPERS (with visual enhancements)
# ============================================================

def add_bullet_content(slide, bullets, top=Inches(1.2), highlight_idx=None):
    """Add bullet list with optional highlighting"""
    cb = add_textbox(slide, Inches(0.4), top, Inches(12.5), Inches(5.5))
    ctf = cb.text_frame; ctf.word_wrap = True
    for i, bullet in enumerate(bullets):
        p = ctf.paragraphs[0] if i == 0 else ctf.add_paragraph()
        p.text = bullet
        if p.runs:
            if highlight_idx and i in highlight_idx:
                set_chinese_font(p.runs[0], Pt(15), True, C['accent'])
            else:
                set_chinese_font(p.runs[0], Pt(14), False, C['d'])
        p.space_after = Pt(6)

def add_table_content(slide, table_data, top=Inches(1.2), col_widths=None):
    """Add professionally styled table"""
    rows = len(table_data); cols = len(table_data[0])
    tw = min(Inches(12.5), prs.slide_width - Inches(0.8))
    tbl = slide.shapes.add_table(rows, cols, Inches(0.4), top, tw, Inches(0.36 * rows)).table
    
    for ri, row in enumerate(table_data):
        for ci, cell_text in enumerate(row):
            cell = tbl.cell(ri, ci); cell.text = str(cell_text)
            cp = cell.text_frame.paragraphs[0]
            cp.font.size = Pt(10) if ri > 0 else Pt(12)
            cp.font.bold = (ri == 0); cp.alignment = PP_ALIGN.CENTER
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            if ri == 0:
                cell.fill.solid(); cell.fill.fore_color.rgb = C['p']
                if cp.runs:
                    set_chinese_font(cp.runs[0], Pt(12), True, C['w'])
            else:
                if cp.runs:
                    set_chinese_font(cp.runs[0], Pt(10), False, C['d'])
                if ri % 2 == 0:
                    cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor(0xE3, 0xF2, 0xFD)
    return tbl

def add_highlight_box(slide, text, top=Inches(6.45)):
    """Add highlighted insight box at bottom"""
    hb = add_rounded_rect(slide, Inches(0.4), top, Inches(12.5), Inches(0.55), RGBColor(0xFF, 0xF3, 0xE0))
    hb.line.color.rgb = C['o']
    htp = hb.text_frame.paragraphs[0]; htp.text = text; htp.alignment = PP_ALIGN.CENTER
    if htp.runs:
        set_chinese_font(htp.runs[0], Pt(12), True, C['d'])

def add_two_column(slide, left_items, right_items, top=Inches(1.2)):
    """Add two-column layout with bullets"""
    lb = add_textbox(slide, Inches(0.4), top, Inches(5.8), Inches(5.8))
    for i, item in enumerate(left_items):
        p = lb.text_frame.paragraphs[0] if i == 0 else lb.text_frame.add_paragraph()
        p.text = item
        if p.runs:
            set_chinese_font(p.runs[0], Pt(12), False, C['d'])
        p.space_after = Pt(4)

    rb = add_textbox(slide, Inches(6.6), top, Inches(5.8), Inches(5.8))
    for i, item in enumerate(right_items):
        p = rb.text_frame.paragraphs[0] if i == 0 else rb.text_frame.add_paragraph()
        p.text = item
        if p.runs:
            set_chinese_font(p.runs[0], Pt(12), False, C['d'])
        p.space_after = Pt(4)


# ============================================================
# MAIN SLIDE GENERATION (69 slides with full visuals)
# ============================================================

# --- Slide 1: Cover ---
title_slide("PharmaIntel 高 ROI 功能改进方案", "数据驱动的产品优化决策报告 | 2026-04-02")
next_figure_num()

# --- Slide 2: Table of Contents ---
s = content_slide("目录", "1")
toc_items = [
    "一、执行摘要 — Top 3 高 ROI 改进推荐总览",
    "二、背景与方法论 — 分析框架与数据来源",
    "三、核心发现摘要 — 三维度关键发现",
    "四、Task 1: 痛点识别与量化（含用户旅程图）",
    "五、Task 2: 三维度 ROI 评估（含评分矩阵图）",
    "六、Task 3: Top 3 高 ROI 改进推荐（含代码对比图）",
    "七、实施路线图（含甘特图）",
    "八、风险管理 & KPI 指标（含风险矩阵图）",
    "九、总结与下一步行动",
]
add_bullet_content(s, toc_items)

# --- Part 1: Executive Summary ---
section_slide("执行摘要", "01", "Top 3 高 ROI 改进措施 | 数据驱动决策")
next_figure_num()

# Slide: Top 3 Overview Table + Bar Chart
s = content_slide("Top 3 高 ROI 改进措施总览", "2")
add_table_content(s, [
    ["排名", "改进名称", "维度", "ROI 分数", "工时", "用户覆盖", "战略价值"],
    ["🥇 #1", "pollTask 静默错误修复", "UX", "27.20", "0.5天", "100%", "数据完整性保障"],
    ["🥈 #2", "查询历史持久化", "Feature", "24.00", "3天", "80%", "用户留存关键"],
    ["🥉 #3", "LLM 报告结果缓存", "Performance", "19.64", "3天", "80%", "性能提升核心"],
], top=Inches(1.15))

draw_bar_chart(s, [
    ("#1 pollTask修复", 27.20),
    ("#2 查询历史", 24.00),
    ("#3 LLM缓存", 19.64),
], Inches(0.4), Inches(4.3), Inches(5.8), Inches(2.0),
    "ROI 分数对比", bar_color=C['primary'])
add_figure_caption(s, "Top 3 改进措施的 ROI 分数横向对比 — 均远超 5.0 阈值标准")
add_source_note(s, "roi_ranking_top10.md 综合计算结果")

# Slide: KPI Dashboard
s = content_slide("关键决策指标仪表盘", "3")
draw_kpi_dashboard(s, [
    ("ROI 均值", "23.61", "远超 5.0 阈值", "↑"),
    ("总工时", "6.5 天", "1 周内可完成", ""),
    ("平均覆盖率", "86.7%", "广泛受益", "↑"),
    ("最高复杂度", "Cx ≤ 2", "低风险可控", "↓"),
    ("候选项基数", "59 个", "全面评估", ""),
    ("检查点通过率", "100%", "59/59 全通过", "↑"),
], Inches(0.4), Inches(1.3), Inches(12.5), Inches(5.5))
add_figure_caption(s, "六大核心决策指标一览 — 所有指标均达到或超过预期目标")

# Slide: Business Impact Comparison
s = content_slide("预期业务影响 — Before vs After 对比", "4")
draw_comparison_before_after(s,
    before_items=[
        "轮询错误可见率：0%（静默吞掉）",
        "历史记录保留期：仅当前会话",
        "LLM 重复查询耗时：15-60 秒/次",
        "API 调用成本：100% 基准",
        "系统稳定性感知：低（错误不可见）",
    ],
    after_items=[
        "轮询错误可见率：100%（友好提示）↑∞",
        "历史记录保留期：7 天持久化 ↑ 从0到7天",
        "LLM 重复查询耗时：<100ms ↑ ↓99.9%",
        "API 调用成本：<50% ↑ ↓50%",
        "系统稳定性感知：高（透明反馈）↑ 显著提升",
    ],
    title="业务影响前后对比分析", x=Inches(0.4), y=Inches(1.2), w=Inches(12.5), h=Inches(5.3))
add_figure_caption(s, "五大核心 KPI 的基线→目标值对比，展示改进的量化收益")
add_highlight_box(s, "核心结论：三项改进合计投入 6.5 人天，预计产出 ROI 均值 23.60，用户覆盖率 86.7%")

# Slide: Action Plan Timeline
s = content_slide("立即行动建议 — Week 1 实施计划", "5")
action_tasks = [
    ("Quick Wins", "pollTask/Tailwind/Toast", 1, 1, []),
    ("Core Feature", "useQueryHistory Hook 开发", 2, 2, [1]),
    ("Core Perf", "cache_manager.py 开发", 2, 2, [1]),
    ("Integration", "App.tsx 集成 + 联调", 4, 1, [2, 3]),
    ("Verification", "集成测试 + 性能基准", 5, 1, [4]),
]
draw_timeline_gantt(s, action_tasks, Inches(0.4), Inches(1.3), Inches(12.5), Inches(4.8),
                   "Week 1 实施甘特图")
add_figure_caption(s, "分阶段实施时间线 — Phase 1-3 并行策略，Day 4 串行集成")
add_source_note(s, "tasks.md 实施任务分解")

# --- Part 2: Background ---
section_slide("背景与方法论", "02", "三维度加权评分模型 | 数据驱动的 ROI 决策框架")
next_figure_num()

# Slide: Analysis Scope Architecture Diagram
s = content_slide("分析范围 — 数据架构全景图", "6")
draw_architecture_diagram(s, [
    ("Task 1 痛点识别层", ["user_journey_map.md", "frontend_ux_diagnosis.md", "performance_report.md", "feature_gap_analysis.md"]),
    ("Task 2 量化评估层", ["ux_scoring_matrix.md", "perf_scoring_matrix.md", "feature_scoring_matrix.md", "roi_ranking_top10.md"]),
    ("Task 3 最终决策层", ["HIGH_ROI_IMPROVEMENT_REPORT.md (本报告)", "代码实施 (3个改进)", "路线图 + 风险管理"]),
], Inches(0.4), Inches(1.3), Inches(12.5), Inches(4.5),
    "三层分析数据架构")
add_figure_caption(s, "三阶段递进式分析架构 — 共 8 份深度报告，覆盖 10,000+ 行代码审查")
add_highlight_box(s, "数据可信度保证：所有代码位置均通过实际文件验证，结论非推测性")

# Slide: ROI Formula Visualization
s = content_slide("ROI 评估公式 — 计算模型可视化", "7")
formula_parts = [
    ("分子 (Numerator)", "Business_Value × Impact_Range × User_Coverage", C['green']),
    ("分母 (Denominator)", "Complexity × Time_Cost (人天)", C['red']),
]
draw_grouped_bar_chart(s, [
    (27.2, 19.64),  # BV proxy values
    (1.0, 1.0),      # Impact Range
    (100, 80),       # User Coverage %
], Inches(4), Inches(1.5), Inches(4), Inches(2.5),
    "分子组成：业务价值 × 影响范围 × 用户覆盖", labels=['业务价值(BV)', '影响范围(IR)', '用户覆盖(UC%)'])

add_table_content(s, [
    ["参数", "符号", "取值范围", "说明"],
    ["业务价值", "BV", "1-10", "对应维度的加权分"],
    ["影响范围", "IR", "0.1-1.0", "全局=1.0, 部分=0.5, 边缘=0.1"],
    ["用户覆盖", "UC", "0-100%", "高频=100%, 中频=60%, 低频=20%"],
    ["复杂度", "Cx", "1-4", "1=简单修改, 4=架构变更"],
    ["工时成本", "TC", "0.5-14天", "基于 Complexity 映射"],
], top=Inches(4.3))
add_figure_caption(s, "ROI 公式完整定义及参数说明 — 公式透明可复现，确保决策公正性")
add_highlight_box(s, 'ROI_Score = (BV × IR × UC%) / (Cx × TC) | 评级: ≥8.0 极高优先 | ≥5.0 高优先')

# Slide: Selection Criteria Checklist
s = content_slide("Top 3 筛选条件（硬性约束矩阵）", "8")
criteria_data = [
    ("约束条件", "阈值要求", "实际满足情况", "状态"),
    ("ROI 分数", "≥ 5.0", "#1=27.20 #2=24.00 #3=19.64", "✅ 远超"),
    ("实施复杂度", "≤ 3", "全部 ≤ 2 (最高 Cx=2)", "✅ 低风险"),
    ("用户覆盖面", "≥ 60%", "平均 86.7%，最低 80%", "✅ 广泛受益"),
    ("维度均衡性", "UX/Perf/Feat 各≥1", "恰好各 1 个", "✅ 完美平衡"),
    ("可行性", "有代码级方案", "具体到文件路径+函数名", "✅ 可直接实施"),
]
add_table_content(s, criteria_data, top=Inches(1.15))
draw_funnel_diagram(s, [
    ("起始候选项池", 59, "100%"),
    ("一轮筛选: ROI≥5 且 Cx≤3", 35, "59%"),
    ("二轮筛选: 覆盖率≥60%", 18, "31%"),
    ("三轮筛选: 维度均衡性", 3, "5%"),
], Inches(8), Inches(1.3), Inches(4.5), Inches(4.0),
    "候选筛选漏斗")
add_figure_caption(s, "从 59 个候选项到最终 Top 3 的四轮筛选过程 — 每轮淘汰率清晰可视")
add_source_note(s, "roi_ranking_top10.md 排行榜数据")

# --- Part 3: Key Findings ---
section_slide("核心发现摘要", "03", "三维度关键发现 | 问题严重度全景图")
next_figure_num()

# Slide: UX Findings with Chart
s = content_slide("UX 维度发现 — 错误处理是最大短板", "9")
draw_horizontal_progress_bars(s, [
    ("静默吞掉错误", 9, 10, "P0 Critical"),
    ("技术堆栈暴露", 8, 10, "P0 Critical"),
    ("无恢复路径", 7, 10, "P1 Major"),
    ("表单复杂度高", 7, 10, "P1 Major"),
    ("进度反馈缺失", 6, 10, "P2 Minor"),
], Inches(0.4), Inches(1.3), Inches(6), Inches(3.2),
    "前端 UX 问题严重度分布", colors=[C['r'], C['r'], C['o'], C['o'], C['y']])
add_figure_caption(s, "图 9：前端 UX 问题按 Pain Score 排序 — 前 5 名均为 Critical/Major 级别")
add_highlight_box(s, "当前 UX 评分: 53/100 → 改进潜力: 79/100（+49.5%）| 最严重: App.tsx L246 catch 静默吞错")

# Slide: Performance Findings Waterfall
s = content_slide("Performance 维度发现 — LLM 是最大瓶颈", "10")
draw_waterfall_chart(s, [
    ("基础耗时", 0),
    ("FDA(PSG)", 45),
    ("EMA延迟", 20),
    ("LLM生成", 30),
    ("其他源", 15),
    ("总计", "total"),
], Inches(0.4), Inches(1.3), Inches(6), Inches(4.0),
    "查询耗时瀑布图（累加构成）")
add_table_content(s, [
    ["瓶颈环节", "P50 耗时", "P95 耗时", "占比", "优化潜力"],
    ["FDA(PSG) Playwright", "45s", "75s", "60%+", "↓87% (API化)"],
    ["LLM 报告生成", "15-30s", "45-60s", "40-50%", "↓99.9% (缓存)"],
    ["EMA 网络延迟", "15s", "30s", "20-40%", "↓50% (缓存)"],
], top=Inches(5.5))
add_figure_caption(s, "图 10：性能瓶颈累加构成分析 — LLM+FDA(PSG) 占总耗时 80%+")
add_source_note(s, "performance_bottleneck_report.md 实测数据估算")

# Slide: Feature Gap Pie
s = content_slide("Feature 维度发现 — 个人化功能最薄弱", "11")
draw_pie_chart_simple(s, [
    ("数据源覆盖", 7, 87.5),
    ("查询功能", 4, 66.7),
    ("数据展示", 3, 50.0),
    ("导出能力", 3, 50.0),
    ("个性化功能", 1, 20.0),
    ("协作功能", 0, 0.0),
    ("AI智能化", 2, 33.3),
], Inches(4.9), Inches(2.8), Inches(1.4),
    "竞品功能覆盖率分布（58 功能点）")
add_figure_caption(s, "图 11：PharmaIntel vs 竞品功能覆盖率饼图 — 总体 55.2%，个人化仅 20%")
add_highlight_box(s, "差异化优势：全球多监管聚合(独家) + AI智能整合(领先) + ICH M13A(行业独有)")

# Slide: Severity vs Feasibility Quadrant
s = content_slide("问题严重度 vs 实施可行性 — 四象限分析", "12")
draw_quadrant_chart(s, [
    ("#1 pollTask修复", 9.5, 5, 18, C['gr'], "UX"),
    ("#2 查询历史", 8.5, 20, 17, C['b'], "Feature"),
    ("#3 LLM缓存", 7.0, 22, 16, C['pu'], "Perf"),
    ("Tailwind修复", 8.0, 5, 32, C['o'], "UX"),
    ("FDA API化", 9.5, 70, 6, C['r'], "Perf"),
], Inches(0.4), Inches(1.3), Inches(6), Inches(5.5),
    "改进措施四象限定位图", xlabel="实施难度 →", ylabel="← 严重度低 严重度高 →")
add_figure_caption(s, "图 12：Top 3 改进全部落在「推荐区域」（第一象限：高价值+低难度）")
add_source_note(s, "综合 Task 1-3 全部分析报告结论")

# --- Part 4: Task 1 Pain Points ---
section_slide("Task 1: 痛点识别与量化", "04", "用户旅程 | UX诊断 | 性能瓶颈 | 功能差距")
next_figure_num()

# Slide: User Journey Map
s = content_slide("用户旅程断点分析 — 7步流程图", "13")
journey = [
    ("输入药名", "150ms防抖", True),
    ("选择剂型", "必填步骤", False),
    ("选择规格", "可选跳过", False),
    ("提交查询", "POST /query", True),
    ("等待处理", "每秒轮询", True),
    ("查看结果", "结构化展示", False),
    ("下载报告", "Word文档", False),
]
draw_user_journey_map(s, journey, [], Inches(0.4), Inches(1.3), Inches(12.5), Inches(5.2))
add_figure_caption(s, "图 13：用户完整旅程地图 — 红色节点标注存在痛点的环节（共 4 处主要痛点）")
add_source_note(s, "user_journey_map.md + App.tsx 流程分析")

# Slide: Pain Points Detail Table
s = content_slide("8 大核心痛点清单 — 优先级排序", "14")
add_table_content(s, [
    ["优先级", "Pain Score", "痛点描述", "发生环节", "影响用户", "类型"],
    ["🔴 P0", "9/10", "长时间等待缺乏精确进度反馈", "等待处理", "100%", "体验"],
    ["🔴 P0", "8/10", "无错误恢复机制，失败需完全重试", "错误场景", "100%", "可靠性"],
    ["🟠 P1", "7/10", "多步骤必填表单复杂度高", "输入环节", "100%", "效率"],
    ["🟡 P2", "6/10", "轮询频率固定（120次/查询）", "等待处理", "100%", "性能"],
    ["🟡 P2", "6/10", "LLM未配置时体验降级明显", "AI整合", "80%", "体验"],
    ["🟡 P2", "6/10", "任务ID未持久化，刷新丢失", "等待处理", "100%", "可靠性"],
    ["🔵 P3", "4/10", "下载无进度指示", "下载环节", "80%", "体验"],
    ["🔵 P3", "4/10", "不支持分享和二次编辑", "结果页", "30%", "功能"],
], top=Inches(1.15))
draw_bar_chart(s, [
    ("P0-进度反馈", 9), ("P0-错误恢复", 8), ("P1-表单复杂", 7),
    ("P2-轮询频率", 6), ("P2-LLM降级", 6), ("P2-ID丢失", 6),
    ("P3-下载进度", 4), ("P3-分享编辑", 4),
], Inches(6.8), Inches(4.5), Inches(5.8), Inches(1.8),
    "Pain Score 分布", bar_color=C['accent'])
add_figure_caption(s, "图 14：8 大核心痛点 Pain Score 分布 — P0/P1 占 37.5%，需优先解决")

# Slide: Latency Distribution
s = content_slide("耗时分布统计 — 各环节性能基线", "15")
latency_data = [
    ("P50 端到端", "~53-80s", "~90-140s"),
    ("P95 含LLM", "~90-140s", "~180-240s"),
    ("最大瓶颈", "LLM 40-50%", "FDA PSG 60%+"),
    ("数据源并行", "25-60s", "max(FDA)"),
    ("优化目标P1", "75s→55s", "-27%"),
    ("优化目标P2", "55s→25s", "-55%"),
]
draw_grouped_bar_chart(s, [
    (53, 90),  # P50 values
    (80, 140), # P95 values
], Inches(0.4), Inches(1.3), Inches(5.5), Inches(2.5),
    "当前 vs 目标耗时对比（秒）", labels=["P50 基线", "P95 基线"])
add_table_content(s, [
    ["指标", "数值", "说明"],
    ["P50 端到端耗时", "~53-80 秒", "不含 LLM 生成的中位数"],
    ["P95 端到端耗时", "~90-140 秒", "包含 LLM + Word 生成的尾部耗时"],
    ["最大瓶颈占比", "LLM 整合 40-50%", "AI 报告生成是主要耗时源"],
    ["FDA(PSG) 耗时", "45-75 秒", "Playwright 动态加载，占总 60%+"],
], top=Inches(4.0))
add_figure_caption(s, "图 15：端到端耗时分布与分阶段优化目标 — 总潜在优化 67%")
add_source_note(s, "main.py asyncio.gather 并行查询逻辑分析")

# Slide: Frontend UX Issues Distribution
s = content_slide("前端 UX 诊断 — 25 个问题分类统计", "16")
draw_pie_chart_simple(s, [
    ("Critical 级别", 5, 20.0),
    ("Major 级别", 10, 40.0),
    ("Minor 级别", 10, 40.0),
], Inches(5.25), Inches(2.55), Inches(1.25),
    "UX 问题严重级别分布")
top5_ux = [
    ("ErrorBoundary 泄露技术堆栈", "8/10", "ErrorBoundary.tsx"),
    ("pollTask catch 静默吞错", "9/10", "App.tsx L246"),
    ("sonner Toast 未使用", "7/10", "main.tsx"),
    ("Tailwind 断点不完整", "8/10", "tailwind.config.js"),
    ("下载无错误保护", "7/10", "App.tsx L145"),
]
add_table_content(s, [
    ["#", "问题描述", "Pain Score", "代码位置"],
    ["C1", "ErrorBoundary 泄露技术堆栈给用户", "8/10", "ErrorBoundary.tsx"],
    ["C2", "pollTask catch 块静默吞掉错误", "9/10", "App.tsx L246"],
    ["C3", "sonner Toast 已安装但完全未使用", "7/10", "main.tsx"],
    ["C4", "Tailwind 响应式断点配置不完整", "8/10", "tailwind.config.js"],
    ["C5", "下载操作无错误保护（可能白屏）", "7/10", "App.tsx L145-L153"],
], top=Inches(4.2))
add_figure_caption(s, "图 16：前端 UX 问题分级统计 — Critical 5 项需立即修复（占 20%）")
add_highlight_box(s, "当前 UX 评分: 53/100 | 改进后目标: 79/100 (+49.5%) | App.tsx 已膨胀至 556 行")

# Slide: 12 Source Timing Chart
s = content_slide("后端性能瓶颈 — 12 数据源耗时排序", "17")
source_timing = [
    ("FDA(openFDA)", 5), ("FDA(Review)", 5), ("DailyMed", 5),
    ("NMPA", 8), ("PubMed", 6), ("CDE 一致性", 12),
    ("PMDA", 15), ("CDE 临床", 15), ("EMA", 30),
    ("CDE 参比", 25), ("ICH M13A", 10), ("FDA(PSG)", 75),
]
draw_bar_chart(s, source_timing, Inches(0.4), Inches(1.3), Inches(12.5), Inches(4.2),
    "各数据源预估响应时间（秒）— 对数坐标", horizontal=True)
add_rect(s, Inches(5.0), Inches(5.5), Inches(0.5), Inches(0.15), C['r'])  # 5s threshold line
sl = add_textbox(s, Inches(5.5), Inches(5.52), Inches(0.8), Inches(0.15))
slp = sl.text_frame.paragraphs[0]; slp.text = "← 5秒阈值线"; slp.alignment = PP_ALIGN.LEFT
set_chinese_font(slp.runs[0], Pt(8), True, C['r'])
add_figure_caption(s, "图 17：12 数据源响应时间排序 — FDA(PSG) 以 75 秒成为最大瓶颈（红色区域）")
add_highlight_box(s, "并行总耗时 ≈ max(所有源) = 75s | 串行总耗时 ≈ 180s | 并行效率提升 58%")

# Slide: Slow Sources Detail
s = content_slide("慢数据源清单 — >5 秒响应的 6 个源", "18")
add_table_content(s, [
    ["数据源", "超时(s)", "预估耗时", "慢的原因", "代码位置"],
    ["FDA(PSG)", "75", "45-75s ⚠️", "Playwright 动态加载", "fda_guidance.py:L199"],
    ["EMA", "60", "15-30s", "欧洲网络延迟+HTML解析", "ema.py:L104"],
    ["CDE 参比制剂", "25", "15-25s", "三源并行+POST 表单", "cde_reflisted.py:L853"],
    ["CDE 临床试验", "20", "10-20s", "Playwright 页面渲染", "cde.py:L63"],
    ["PMDA", "15", "10-20s", "日本网络延迟", "pmda.py:L88"],
    ["ICH M13A", "60", "5-10s", "PDF 解析(缓存后快)", "ich_m13a.py:L180"],
], top=Inches(1.15))
draw_bar_chart(s, [
    ("FDA(PSG)", 75), ("EMA", 22.5), ("CDE参比", 20),
    ("CDE临床", 15), ("PMDA", 15), ("ICH M13A", 7.5),
], Inches(0.4), Inches(4.5), Inches(5.5), Inches(1.8),
    "慢源耗时对比（秒）", bar_color=C['r'])
add_figure_caption(s, "图 18：6 个慢数据源详细分析 — 红色柱表示超过 5 秒阈值")
add_source_note(s, "sources/ 目录下各源实现文件 timeout 配置")

# Slide: Feature Gap Matrix
s = content_slide("功能差距分析 — 竞品覆盖率矩阵", "19")
gap_data = [
    ("数据源覆盖", 7, 8, "87.5%", C['gr']),
    ("查询功能", 4, 6, "66.7%", C['b']),
    ("数据展示", 3, 6, "50.0%", C['y']),
    ("导出能力", 3, 6, "50.0%", C['y']),
    ("个性化功能", 1, 5, "20.0%", C['r']),
    ("协作功能", 0, 4, "0.0%", C['r']),
    ("AI/智能化", 2, 6, "33.3%", C['o']),
]
draw_grouped_bar_chart(s, [
    (87.5, 20),  # Coverage %
    (66.7, 50),  # Coverage %
], Inches(0.4), Inches(1.3), Inches(5), Inches(2.5),
    "覆盖率 vs 缺口数", labels=['优秀(>80%)', '中等(50-70%)'])
add_table_content(s, [
    ["维度", "总数", "已实现", "覆盖率", "状态评价"],
    ["数据源覆盖", "8", "7", "87.5%", "✅ 优秀"],
    ["查询功能", "6", "4", "66.7%", "⚠️ 良好"],
    ["数据展示", "6", "3", "50.0%", "⚠️ 中等"],
    ["导出能力", "6", "3", "50.0%", "⚠️ 中等"],
    ["个性化功能", "5", "1", "20.0%", "🔴 较差"],
    ["协作功能", "4", "0", "0.0%", "🔴 缺失"],
    ["AI/智能化", "6", "2", "33.3%", "⚠️ 发展中"],
    ["**合计**", "**41**", "**20**", "**55.2%**", "**待提升**"],
], top=Inches(4.0))
add_figure_caption(s, "图 19：七大维度功能覆盖率对比 — 个人化和协作是最大短板")
add_highlight_box(s, "四大核心优势不可复制：①全球多监管聚合 ②AI跨区整合 ③ICH M13A独家 ④中国合规数据")

# --- Part 5: Task 2 ROI Evaluation ---
section_slide("Task 2: 三维度 ROI 评估", "05", "量化评分 | 综合排名 | 数据驱动决策")
next_figure_num()

# Slide: UX Scoring Model
s = content_slide("UX 评分模型 — 三维加权公式", "20")
add_table_content(s, [
    ["评分项", "权重", "评分标准（1-10 分制）"],
    ["痛点严重度\n(Pain Score)", "40%", "1=轻微不便 → 10=完全阻断核心流程"],
    ["使用频率\n(Usage Freq)", "30%", "高频(每日)=10 → 中频(每周)=7 → 低频(每月)=4"],
    ["满意度基线\n(CSAT Baseline)", "30%", "1星=极度不满 → 3星=一般 → 5星=满意"],
], top=Inches(1.15))
draw_radar_concept(s, ["痛点严重度", "使用频率", "满意度"], [8.5, 9.0, 2.0],
               Inches(4), Inches(1.3), Inches(2.5),
               "UX 三维评分雷达概念图")
add_figure_caption(s, "图 20：UX 评分三维模型 — 当前系统在严重度和频率上得分很高，但满意度极低（拉低总分）")
add_highlight_box(s, '公式: UX_Score = Pain×0.4 + Freq×0.3 + CSAT×0.3×2（归一化至 1-10）')

# Slide: UX Top 15
s = content_slide("UX 评分矩阵 — Top 15 排名", "21")
ux_top15 = [
    ("UX-001", "长时间等待缺乏精确进度反馈", 9, 10, 2, 8.2),
    ("UX-019", "FDA(PSG) Playwright 耗时 45-75s", 8, 10, 2, 8.0),
    ("UX-025", "药品对比功能缺失", 8, 9, 2, 7.8),
    ("UX-002", "ErrorBoundary 泄露技术堆栈", 8, 10, 1, 7.5),
    ("UX-003", "sonner Toast 未集成", 7, 10, 2, 7.2),
    ("UX-004", "Tailwind 断点不完整", 8, 10, 2, 7.2),
    ("UX-005", "pollTask 静默吞错", 9, 10, 1, 7.2),
    ("UX-006", "App.tsx 556 行膨胀", 7, 10, 2, 7.0),
    ("UX-007", "无骨架屏", 7, 10, 2, 7.0),
]
add_table_content(s, [
    ["排名", "ID", "问题名称", "Pain", "Freq", "CSAT", "加权分"],
    ["1", "UX-001", "长时间等待缺乏精确进度反馈", "9", "10", "2", "**8.2**"],
    ["2", "UX-019", "FDA(PSG) Playwright 耗时 45-75s", "8", "10", "2", "**8.0**"],
    ["3", "UX-025", "药品对比功能缺失", "8", "9", "2", "**7.8**"],
    ["4", "UX-002", "ErrorBoundary 泄露技术堆栈", "8", "10", "1", "7.5"],
    ["5", "UX-003", "sonner Toast 未集成", "7", "10", "2", "7.2"],
    ["6", "UX-004", "Tailwind 断点不完整", "8", "10", "2", "7.2"],
    ["7", "UX-005", "pollTask 静默吞错", "9", "10", "1", "7.2"],
    ["8", "UX-006", "App.tsx 556 行膨胀", "7", "10", "2", "7.0"],
    ["9", "UX-007", "无骨架屏", "7", "10", "2", "7.0"],
    ["10", "UX-008", "API 错误消息技术化", "7", "9", "2", "6.9"],
], top=Inches(1.15))
draw_bar_chart(s, [(f"#{i}", s) for i, s in enumerate([8.2, 8.0, 7.8, 7.5, 7.2, 7.2, 7.2, 7.0, 7.0, 6.9])],
             Inches(6.8), Inches(4.5), Inches(5.8), Inches(2.0),
             "UX 加权分 Top 10", bar_color=C['b'])
add_figure_caption(s, "图 21：UX 评分矩阵 Top 10 — 平均分 6.1/10，Critical/Major 占 70.9%")

# Slide: Performance Top 10
s = content_slide("Performance 评分矩阵 — Top 10 排名", "22")
add_table_content(s, [
    ["排名", "优化项", "Perf_Score", "Latency", "Resource", "Scalability"],
    ["🥇 1", "FDA(PSG) API 化", "**9.4**", "10", "10", "8"],
    ["🥈 2", "Redis 缓存系统", "**9.1**", "10", "9", "8"],
    ["🥉 3", "EMA/PMDA 缓存", "**8.0**", "9", "7", "7"],
    ["4", "模型降级策略", "**7.4**", "8", "8", "6"],
    ["5", "WebSocket 替代轮询", "**7.2**", "9", "6", "6"],
    ["6", "任务队列 Redis 化", "**7.1**", "7", "9", "8"],
    ["7", "LLM 流式输出", "**7.1**", "9", "6", "6"],
    ["8", "CDE 参比缓存", "**7.0**", "9", "6", "5"],
    ["9", "CDN 代理部署", "**6.7**", "8", "7", "5"],
    ["10", "超时时间优化", "**6.0**", "7", "6", "5"],
], top=Inches(1.15))
draw_bar_chart(s, [
    ("FDA API化", 9.4), ("Redis缓存", 9.1), ("EMA缓存", 8.0),
    ("模型降级", 7.4), ("WebSocket", 7.2), ("Redis队列", 7.1),
    ("LLM流式", 7.1), ("CDE缓存", 7.0), ("CDN部署", 6.7),
], Inches(0.4), Inches(4.5), Inches(5.5), Inches(1.8),
    "Performance Score Top 8", bar_color=C['pu'])
add_figure_caption(s, "图 22：性能优化候选项评分 — 延迟权重 40% + 资源 30% + 可扩展性 30%")
add_highlight_box(s, "Perf_Score = Latency×0.4 + Resource×0.3 + Scalability×0.3")

# Slide: Feature Top 10
s = content_slide("Feature 评分矩阵 — Top 10 排名", "23")
add_table_content(s, [
    ["排名", "功能", "BV", "CA", "NU", "Score"],
    ["🥇 1", "药品对比功能", "10", "7", "8", "**💎 8.50**"],
    ["🥈 2", "PubMed LLM 增强", "8", "9", "7", "**💎 8.00**"],
    ["🥈 3", "NMPA 数据源完善", "8", "9", "7", "**💎 8.00**"],
    ["4", "CDE 参比填充", "9", "8", "6", "🔶 7.80"],
    ["5", "查询历史持久化", "9", "6", "7", "🔶 7.50"],
    ["6", "批量导入药名列表", "8", "7", "7", "🔶 7.40"],
    ["7", "Excel 格式导出", "8", "6", "7", "🔷 7.20"],
    ["8", "自定义报告模板", "7", "8", "6", "🔷 7.00"],
    ["9", "收藏/书签功能", "8", "6", "6", "🔸 6.90"],
    ["10", "认证授权 RBAC", "10", "4", "5", "🔸 6.70"],
], top=Inches(1.15))
draw_bar_chart(s, [
    ("药品对比", 8.50), ("Pubmed LLM", 8.00), ("NMPA完善", 8.00),
    ("CDE填充", 7.80), ("查询历史", 7.50), ("批量导入", 7.40),
    ("Excel导出", 7.20), ("自定义模板", 7.00), ("收藏书签", 6.90),
], Inches(0.4), Inches(4.5), Inches(5.5), Inches(1.8),
    "Feature Score Top 9", bar_color=C['pu'])
add_figure_caption(s, "图 23：功能增强评分 — 业务价值 40% + 差异化竞争力 30% + 新用户吸引力 30%")
add_highlight_box(s, "钻石级(Diamond)仅 3 项(12%) | 符合 Beta 阶段产品特征")

# Slide: ROI Top 10 Ranking
s = content_slide("ROI 综合计算 — Top 10 排行榜", "24")
add_table_content(s, [
    ["排名", "候选项", "维度", "BV", "IR", "UC%", "Cx", "TC", "**ROI**"],
    ["1", "pollTask 静默错误修复", "UX", "8.5", "1.0", "100", "1", "0.5", "**27.20**"],
    ["2", "查询历史持久化", "Feat", "9.0", "0.5", "80", "2", "3", "**24.00**"],
    ["3", "实时进度反馈", "Journ", "9.0", "1.0", "100", "2", "3", "**24.00**"],
    ["4", "sonner Toast 集成", "UX", "9.0", "1.0", "100", "1", "1", "**15.60**"],
    ["5", "ErrorBoundary 友好化", "UX", "9.0", "1.0", "100", "1", "1", "**15.60**"],
    ["6", "Tailwind 断点修复", "UX", "8.0", "1.0", "100", "1", "0.5", "**21.33**"],
    ["7", "收藏/书签功能", "Feat", "8.5", "0.5", "70", "2", "3", "**15.86**"],
    ["8", "LLM 报告缓存", "Perf", "8.5", "1.0", "80", "2", "3", "**19.64**"],
    ["9", "Redis 缓存系统", "Perf", "9.0", "1.0", "100", "3", "5", "**11.20**"],
    ["10", "批量导入 UI", "Feat", "8.0", "0.5", "50", "2", "2", "**14.66**"],
], top=Inches(1.15))
draw_bar_chart(s, [
    ("#1 pollTask", 27.20), ("#2 查询历史", 24.00), ("#3 进度反馈", 24.00),
    ("#4 sonner", 15.60), ("#5 ErrorBound", 15.60), ("#6 Tailwind", 21.33),
    ("#7 收藏", 15.86), ("#8 LLM缓存", 19.64), ("#9 Redis", 11.20), ("#10 批量", 14.66),
], Inches(0.4), Inches(4.5), Inches(5.5), Inches(1.8),
    "ROI Score Top 10（对数坐标）", bar_color=C['a'])
add_figure_caption(s, "图 24：综合 ROI 排行榜 — Quick Wins(Cx=1) 可 Day 1 全部完成")
add_highlight_box(s, "维度分布: UX 40% / Feature 30% / Performance 20% / Journey 10%")

# --- Part 6: Task 3 Recommendations ---
section_slide("Task 3: Top 3 高 ROI 改进推荐", "06", "详细实施方案 | 代码级描述 | DoD 验收标准")
next_figure_num()

# Slide: Selection Funnel
s = content_slide("最终筛选过程 — 从 59 个到 3 个", "25")
draw_funnel_diagram(s, [
    ("起始: 59 个独立候选项", 59, "100%"),
    ("Round 1: ROI≥5 且 Cx≤3", 35, "59%"),
    ("Round 2: 覆盖率≥60%", 18, "31%"),
    ("Round 3: 维度均衡(UX/Perf/Feat)", 3, "5%"),
], Inches(3.5), Inches(1.3), Inches(6), Inches(4.2),
    "四轮筛选漏斗图")
add_bullet_content(s, [
    "✅ 最终入选 Top 3（满足全部硬性约束）：",
    "  🥇 #1 pollTask 静默错误修复（UX, ROI=27.20, 0.5天）",
    "  🥈 #2 查询历史持久化（Feature, ROI=24.00, 3天）",
    "  🥉 #3 LLM 报告结果缓存（Performance, ROI=19.64, 3天）",
    "",
    "筛选条件回顾:",
    "  • ROI ≥ 5.0 ✅（最低 19.64）",
    "  • 复杂度 ≤ 3 ✅（最高 Cx=2）",
    "  • 用户覆盖 ≥ 60% ✅（最低 80%）",
    "  • 维度均衡: UX/Perf/Feat 各 1 个 ✅",
], top=Inches(5.7))
add_figure_caption(s, "图 25：候选项筛选漏斗 — 展示从 59 个到 3 个的数据驱动筛选过程")

# Slide: #1 Details - SMART Goal
s = content_slide("#1: pollTask 静默错误修复（UX 维度）", "26")
add_bullet_content(s, [
    "📌 SMART 目标：",
    "  Specific：修复 App.tsx L246 的空 catch 块，使轮询错误可被用户感知",
    "  Measurable：错误捕获率从 0% → 100%，友好度达 5 星",
    "  Achievable：单行级修改，无需新依赖",
    "  Relevant：解决 Critical #C2（Pain Score 8/10）",
    "  Time-bound：0.5 天内完成",
    "",
    "📁 涉及文件：pharmaintel-ui/src/App.tsx（L236-L249）",
    "🔧 所需资源：零新增依赖（复用 sonner toast，已安装未使用）",
])
add_table_content(s, [
    ["类型", "验收标准", "验证方法"],
    ["功能", "断网触发 catch，控制台输出 'Polling error:' 日志", "Chrome DevTools Network 面板"],
    ["功能", "页面显示红色错误提示文字（非白屏崩溃）", "手动断网测试"],
    ["功能", "loading 动画停止（按钮恢复可点击）", "UI 状态检查"],
    ["功能", "轮询定时器被正确清理（无持续请求）", "Network 面板确认"],
    ["性能", "catch 处理 <1ms 开销（无性能回归）", "Performance 面板"],
    ["质量", "ESLint 检查通过（无 new errors）", "npm run lint"],
], top=Inches(4.2))
add_figure_caption(s, "图 26：改进 #1 SMART 目标与 DoD 验收标准")

# Slide: #1 Code Comparison
s = content_slide("#1 — Before & After 代码对比", "27")
draw_comparison_before_after(s,
    before_items=[
        "// ❌ BEFORE (当前有缺陷)",
        "",
        "catch { /* ignore */ }",
        "  ^^^ PROBLEM: 完全静默吞掉！",
        "",
        "• 用户不知道发生了什么错误",
        "• 无法采取任何恢复行动",
        "• 调试信息完全丢失",
    ],
    after_items=[
        "// ✅ AFTER (修复后)",
        "",
        "} catch (err) {",
        "  console.error('Polling error:', err);",
        "  const msg = err instanceof Error",
        "    ? err.message : '网络错误';",
        "  setError(msg);",
        "  setLoading(false);",
        "  clearInterval(pollRef.current);",
        "}",
        "",
        "• 完整错误处理链（4步）",
        "• 改动量：<10 行代码",
        "• 影响：100% 查询用户受益",
    ],
    title="代码级对比：App.tsx L236-L249 catch 块改写", x=Inches(0.4), y=Inches(1.15), w=Inches(12.5), h=Inches(5.4))
add_figure_caption(s, "图 27：pollTask 错误处理 Before vs After 代码对比 — 核心变化：空 catch → 完整处理链")
add_source_note(s, "pharmaintel-ui/src/App.tsx")

# Slide: #2 Details
s = content_slide("#2: 查询历史持久化（Feature 维度）", "28")
add_bullet_content(s, [
    "📌 SMART 目标：",
    "  Specific：localStorage + 双层存储的查询历史，跨会话保留 7 天",
    "  Measurable：保留期从'仅当前会话'→'7天'，支持分页（20 条/页）",
    "  Achievable：后端已有 SQLite 持久化基础，仅需前端 Hook + API 对接",
    "  Relevant：解决 Top 1 高频缺失功能（用户需求 9/10）",
    "  Time-bound：3 天内完成",
    "",
    "📁 新建文件：hooks/useQueryHistory.ts（82 行 Custom Hook）",
    "📁 修改文件：StatusPage.tsx + App.tsx",
    "",
    "🔧 核心设计参数：",
    "  MAX_ENTRIES = 200（超出 FIFO 淘汰）",
    "  TTL = 7 天（自动过期清理）",
    "  存储方案：localStorage（浏览器原生，~200KB）",
])
add_table_content(s, [
    ["类型", "验收标准", "验证方法"],
    ["功能", "刷新页面 → 显示该条历史记录", "页面刷新测试"],
    ["功能", "重启后端服务 → 历史不丢失", "服务重启测试"],
    ["功能", "支持删除单条 + 批量清理", "UI 操作测试"],
    ["功能", "超过 200 条自动淘汰最早记录", "边界测试（插入201条）"],
    ["性能", "localStorage 读写 <10ms（200条内）", "Performance 面板"],
    ["质量", "TypeScript strict 编译通过", "tsc --noEmit"],
], top=Inches(4.2))
add_figure_caption(s, "图 28：改进 #2 SMART 目标与 DoD 验收标准")

# Slide: #2 Data Structure
s = content_slide("#2 — 核心数据结构设计", "29")
add_two_column(s,
    [
        "QueryHistoryItem 接口：",
        "",
        "interface QueryHistoryItem {",
        "  id: string;",
        "  drug_name: string;",
        "  dosage_form?: string;",
        "  specification?: string;",
        "  task_id: string;",
        "  status: 'DONE'|'ERROR';",
        "  created_at: string;",
        "  completed_at?: string;",
        "  report_path?: string;",
        "  summary?: {",
        "    fda_brand_name?: string;",
        "    ema_status?: string;",
        "    ich_low_risk?: boolean;",
        "    llm_available?: boolean;",
        "  };",
        "}",
    ],
    [
        "UseQueryHistoryReturn 接口：",
        "",
        "{",
        "  history: QueryHistoryItem[];",
        "  loading: boolean;",
        "  error: string | null;",
        "",
        "  addHistory(item) => void;",
        "  removeHistory(id) => void;",
        "  clearHistory(days?) => void;",
        "  getHistoryById(id) => ?Item;",
        "}",
        "",
        "存储方案：localStorage",
        "  配额: 通常 5-10MB",
        "  200条 × ~1KB = ~200KB",
        "  无需额外依赖",
    ],
)
add_figure_caption(s, "图 29：查询历史持久化的 TypeScript 接口设计")
add_highlight_box(s, "集成点：App.tsx 中 task.status === 'DONE' 时自动调用 addHistory() 写入")

# Slide: #3 Details
s = content_slide("#3: LLM 报告结果缓存（Performance 维度）", "30")
add_bullet_content(s, [
    "📌 SMART 目标：",
    "  Specific：llm_integration.py 增加内存缓存层，drug_name+dosage_form 为 key",
    "  Measurable：相同药品重复查询，LLM 调用从 N 次→1 次，命中率 > 80%",
    "  Achievable：纯内存缓存（Python dict），无需 Redis",
    "  Relevant：解决 Top 3 性能瓶颈（LLM 占总耗时 40-50%）",
    "  Time-bound：3 天内完成",
    "",
    "📁 新建：cache_manager.py（ReportCacheManager 类）",
    "📁 修改：llm_integration.py + config.py（新增 3 项配置）",
    "",
    "🔧 核心设计参数：",
    "  容量上限：1000 条（LRU 淘汰）",
    "  TTL：7 天 = 604800 秒",
    "  线程安全：threading.RLock()",
])
add_table_content(s, [
    ["类型", "验收标准", "验证方法"],
    ["功能", "首次查询→调 LLM→返回 ✓ | 再次→不调 LLM→直接返回 ✓", "日志确认 Cache HIT/MISS"],
    ["功能", "7天后再次查询→过期→重新调用 ✓", "时钟推进测试"],
    ["功能", "缓存满1000条→自动淘汰最旧 ✓ | 手动 invalidate ✓", "压力测试"],
    ["性能", "缓存命中响应 <5ms（vs 未缓存 15-60s）", "加速 3000-12000x"],
    ["质量", "并发 10 线程安全（无竞态/死锁）", "threading 压测"],
], top=Inches(4.2))
add_figure_caption(s, "图 30：改进 #3 SMART 目标与 DoD 验收标准")

# Slide: #3 Cache Strategy
s = content_slide("#3 — 缓存策略设计与集成逻辑", "31")
add_two_column(s,
    [
        "缓存键设计：",
        "",
        "key = 'llm_report:'",
        "      + '{normalized_name}'",
        "      + '{dosage_form}'",
        "",
        "示例：",
        "'llm_report:metforminhcl:tablet'",
        "'llm_report:atorvastatin:default'",
        "",
        "规范化规则：",
        "  • 小写 + 去空格",
        "  • 剂型为空则用 'default'",
    ],
    [
        "CachedReport 结构：",
        "",
        "@dataclass",
        "class CachedReport:",
        "  report_text: str       # Markdown",
        "  model_used: str        # 模型名",
        "  created_at: float      # 时间戳",
        "  token_count: int       # Token 数",
        "  hit_count: int         # 命中次数",
        "  source_hash: str       # 数据哈希",
        "",
        "淘汰策略：",
        "  • 容量限制：1000 条",
        "  • TTL 过期：7 天",
        "  • 手动失效：invalidate()",
    ],
)
add_figure_caption(s, "图 31：LLM 缓存的键设计、数据结构与淘汰策略")
add_highlight_box(s, "三步集成法：STEP1 cache.get() → STEP2 call LLM API → STEP3 cache.set()")

# --- Part 7: Roadmap ---
section_slide("实施路线图与资源规划", "07", "Week 1冲刺计划 | 里程碑 | KPI 指标")
next_figure_num()

# Slide: Gantt Chart
s = content_slide("Week 1 分阶段实施甘特图", "32")
gantt_tasks = [
    ("pollTask 错误修复", "Phase 1", 1, 0.5, []),
    ("Tailwind 断点补全", "Phase 1", 1, 0.5, []),
    ("sonner Toast 集成", "Phase 1", 1, 1, []),
    ("Phase 1 自测", "Phase 1", 1, 0.2, [1,2,3]),
    ("useQueryHistory Hook", "Phase 2", 2, 2, [4]),
    ("StatusPage 历史改造", "Phase 2", 3, 1, [5]),
    ("cache_manager.py 开发", "Phase 2", 3, 1.5, []),
    ("llm_integration 集成", "Phase 2", 4, 1, [7]),
    ("App.tsx 历史写入", "Phase 2", 4, 0.5, [8]),
    ("集成测试 E2E", "Phase 3", 5, 1, [9,10]),
    ("性能基准测试", "Phase 3", 5, 1, [9,10]),
    ("文档更新+发布准备", "Phase 3", 5, 0.5, [11]),
]
draw_timeline_gantt(s, gantt_tasks, Inches(0.4), Inches(1.2), Inches(12.5), Inches(5.0),
                   "Week 1 实施甘特图（含依赖关系）")
add_figure_caption(s, "图 32：Week 1 实施甘特图 — Day 1 三个 Quick Win 完全并行")
add_source_note(s, "tasks.md 任务分解")

# Slide: Team Allocation
s = content_slide("团队角色分工与资源分配", "33")
add_table_content(s, [
    ["角色", "人数", "主要职责", "涉及改进项", "并行可能性"],
    ["前端工程师", "1 人", "React/TypeScript 改进", "#1 修复, #2 历史 UI, Toast, Tailwind", "Day 2-3 与后端并行"],
    ["后端工程师", "1 人", "Python/FastAPI 改进", "#3 LLM 缓存层, cache_manager, config", "Day 2-3 与前端并行"],
    ["QA 工程师", "0.5 人", "测试用例编写与执行", "全部 3 项功能/性能/回归测试", "Day 5 集中执行"],
    ["产品经理", "0.2 人", "DoD checklist 签字确认", "验收标准确认", "全程参与"],
    ["**总计**", "**2.7 人天**", "~3 人日（含沟通 buffer）", "", ""],
], top=Inches(1.15))
draw_pie_chart_simple(s, [
    ("前端工作", 55), ("后端工作", 30), ("QA工作", 10), ("PM工作", 5),
], Inches(6.25), Inches(2.55), Inches(1.75),
    "工时分配比例")
add_figure_caption(s, "图 33：团队资源分配与工时比例 — 前后端可充分并行")
add_highlight_box(s, "并行策略：Day 1 三个 Quick Win 完全并行 | Day 2-3 前后端分离 | Day 4 串行集成")

# Slide: Milestones
s = content_slide("里程碑定义 — 三阶段交付物", "34")
milestone_data = [
    ("M1", "Day 1 结束", "3 个 Critical UX 缺陷修复", "[✓] 错误可见 [✓] Toast可用 [✓] 响应式正常"),
    ("M2", "Day 4 结束", "查询历史 + LLM 缓存上线", "[✓] 历史7天 [✓] 缓存<100ms [✓] API减半"),
    ("M3", "Day 5 结束", "完整测试报告 + 文档就绪", "[✓] DoD全pass [✓] 性能达标 [✓] CHANGELOG更新"),
]
add_table_content(s, milestone_data, top=Inches(1.15))
# Milestone markers visual
for mi, (mn, mt, deliverables, checks) in enumerate(milestone_data):
    my = Inches(1.5) + mi * Inches(4)
    md = add_diamond(s, my, Inches(5.6), Inches(0.22), Inches(0.22), C['a'])
    mlt = add_textbox(s, my + Inches(0.3), Inches(5.55), Inches(1.2), Inches(0.22))
    mlp = mlt.text_frame.paragraphs[0]; mlp.text = f"{mn}: {mt}"; mlp.alignment = PP_ALIGN.LEFT
    set_chinese_font(mlp.runs[0], Pt(11), True, C['d'])
add_figure_caption(s, "图 34：三阶段里程碑定义与交付物验收标准")
add_source_note(s, "M1-M3 分别在 Day 1/Day 4/Day 5 结束时验证")

# Slide: Parallel Execution Analysis
s = content_slide("并行执行可能性分析", "35")
parallel_info = [
    ("✅ Day 1 — 3 个 Quick Win 完全并行", "互不依赖，不同文件", ["App.tsx", "tailwind.config.js", "main.tsx"]),
    ("✅ Day 2-3 — #2 和 #3 可并行", "前后端分离", ["useQueryHistory.ts", "StatusPage.tsx", "cache_manager.py", "config.py"]),
    ("⚠️ Day 4 — 需要串行集成", "App.tsx 同时涉及前后端改动", ["建议先 Mock 后联调"]),
]
for pi, (title, desc, files) in enumerate(parallel_info):
    py = Inches(1.2) + pi * Inches(1.9)
    pb = add_rounded_rect(s, Inches(0.4), py, Inches(12.5), Inches(1.7),
                     C['gr'] if '✅' in title else C['o'])
    pt = add_textbox(s, Inches(0.55), py + Inches(0.1), Inches(12), Inches(1.5))
    pf = pt.text_frame; pf.word_wrap = True
    pfp = pf.paragraphs[0]; pfp.text = title
    if pfp.runs:
        set_chinese_font(pfp.runs[0], Pt(13), True, C['w'])
    ds = add_textbox(s, Inches(0.55), py + Inches(0.55), Inches(12), Inches(0.8))
    dsf = ds.text_frame; dsf.word_wrap = True; dsp = dsf.paragraphs[0]; dsp.text = desc
    if dsp.runs:
        set_chinese_font(dsp.runs[0], Pt(10), False, C['d'])
    fl = add_textbox(s, Inches(0.55), py + Inches(1.25), Inches(12), Inches(0.35))
    flf = fl.text_frame; flf.word_wrap = True; flfp = flf.paragraphs[0]; flfp.text = "涉及文件: " + ", ".join(files)
    if flfp.runs:
        set_chinese_font(flfp.runs[0], Pt(8), False, C['g'])
add_figure_caption(s, "图 35：并行执行策略分析 — 充分利用并行能力缩短工期")
add_highlight_box(s, "风险缓解：前后端先各自 Mock 对方接口，最后 Day 4 联调集成")

# --- Part 8: Risk & KPI ---
section_slide("风险管理 & KPI 指标", "08", "风险评估 | 缓解措施 | 成功指标定义")
next_figure_num()

# Slide: Technical Risk Matrix
s = content_slide("技术风险矩阵 — 四象限风险评估", "36")
draw_quadrant_chart(s, [
    ("localStorage 配额耗尽", 3, 5, 12, C['o'], "Tech"),
    ("LLM 缓存数据过时", 5, 8, 15, C['r'], "Tech"),
    ("并发竞态条件", 1.5, 8, 12, C['o'], "Tech"),
    ("隐私模式禁用 localStorage", 2, 5, 10, C['y'], "Tech"),
    ("开发资源不足", 5, 8, 15, C['r'], "Resource"),
    ("测试环境不稳定", 2, 5, 10, C['y'], "Resource"),
    ("依赖库版本冲突", 1, 3, 5, C['y'], "Resource"),
    ("Day 1 任务延期", 4, 5, 10, C['o'], "Schedule"),
    ("前后端集成困难", 1.5, 8, 12, C['r'], "Tech"),
    ("Day 5 发现 regression", 4, 5, 10, C['o'], "Schedule"),
], Inches(0.4), Inches(1.3), Inches(6), Inches(5.5),
    "综合风险评估矩阵", xlabel="发生概率 →", ylabel="← 影响程度低  影响程度高 →")
add_figure_caption(s, "图 36：技术/资源/进度风险综合评估矩阵 — 多数落入中低风险区")
add_highlight_box(s, "总体风险评级：中等偏低（大部分概率<50%，均有明确缓解措施）")

# Slide: KPI Dashboard
s = content_slide("成功指标 KPI 定义（Week 1 目标）", "37")
draw_kpi_dashboard(s, [
    ("轮询错误捕获率", "100%", "基线: 0%", "↑"),
    ("历史记录保留期", "7 天", "基线: 仅会话", ""),
    ("LLM 重复查询耗时", "<100ms", "基线: 15-60s", "↓"),
    ("LLM API 调用次数", "≤50次/百次", "基线: 100 次", "↓"),
    ("代码覆盖率", "≥ 80%", "基线: 0%", ""),
    ("错误恢复时间", "< 5 秒", "基线: ∞", ""),
], Inches(0.4), Inches(1.3), Inches(12.5), Inches(5.5),
    "六维 KPI 目标仪表盘")
add_figure_caption(s, "图 37：Week 1 成功指标定义 — 所有指标均可量化测量")
add_source_note(s, "KPI 来源：DoD checklist + A/B 测试 + 监控面板")

# Slide: ROI Verification Methods
s = content_slide("ROI 验证方法 — 三维度测量体系", "38")
verif_methods = [
    ("#1 pollTask 修复验证", [
        "A/B 测试：部署前统计'查询失败但用户不知情'的比例",
        "监控指标：catch 块添加 analytics.track('polling_error')",
        "用户反馈：ErrorBoundary 触发率变化（预期下降）",
    ]),
    ("#2 查询历史验证", [
        "埋点统计：追踪 addHistory 调用次数",
        "A/B 测试：对照组 vs 实验组 7 日留存率差异",
        "NPS 评分：部署前后满意度调查，目标提升 ≥ 10 分",
    ]),
    ("#3 LLM 缓存验证", [
        "缓存仪表盘：/health/cache 端点暴露 get_stats() 结果",
        "成本对比：部署前后 LLM API 月度账单对比",
        "用户感知：NPS 提升 ≥ 15 分",
    ]),
]
for vi, (vname, methods) in enumerate(verif_methods):
    vy = Inches(1.2) + vi * Inches(2.05)
    vb = add_rounded_rect(s, Inches(0.4), vy, Inches(12.5), Inches(1.9),
                       C['b'] if vi < 2 else (C['s'] if vi < 2 else C['pu']))
    vt = add_textbox(s, Inches(0.55), vy + Inches(0.08), Inches(12), Inches(0.35))
    vtp = vt.text_frame; vtp.word_wrap = True; vpp = vtp.paragraphs[0]; vpp.text = vname
    if vpp.runs:
        set_chinese_font(vpp.runs[0], Pt(12), True, C['w'])
    for mi, method in enumerate(methods):
        mt = add_textbox(s, Inches(0.55), vy + Inches(0.45) + mi*Inches(0.35), Inches(11.5), Inches(0.32))
        mtf = mt.text_frame; mtf.word_wrap = True; mpp = mtf.paragraphs[0]; mpp.text = f"• {method}"
        if mpp.runs:
            set_chinese_font(mpp.runs[0], Pt(9), False, C['d'])
add_figure_caption(s, "图 38：三维度 ROI 验证方法 — 确保改进效果可量化追踪")

# --- Part 9: Summary ---
section_slide("总结与下一步行动", "09", "决策摘要 | 行动计划 | 长期展望")
next_figure_num()

# Slide: Decision Summary One-Pager
s = content_slide("决策摘要（一页纸）", "39")
decision_bullets = [
    "🏆 TOP 3 HIGH ROI IMPROVEMENTS:",
    "  🥇 #1 pollTask 静默错误修复（UX, ROI=27.20, 0.5天）",
    "  🥈 #2 查询历史持久化（Feature, ROI=24.00, 3天）",
    "  🥉 #3 LLM 报告结果缓存（Performance, ROI=19.64, 3天）",
    "",
    "✅ KEY DECISION BASIS:",
    "  • Dimensional balance: UX / Feature / Performance one each",
    "  • Average ROI: 23.61 (far exceeds 5.0 threshold)",
    "  • Total effort: 6.5 days (completable within 1 week)",
    "  • User coverage: 86.7% (broadly beneficial)",
    "  • Implementation risk: Low (all Cx ≤ 2)",
    "",
    "📈 EXPECTED BUSINESS IMPACT:",
    "  • Polling error visibility: 0% → 100%",
    "  • LLM repeat query time: 15-60s → <100ms (↓99.9%)",
    "  • API call cost: Reduce by ≥ 50%",
]
add_bullet_content(s, decision_bullets)
draw_bar_chart(s, [
    ("#1 pollTask", 27.20), ("#2 查询历史", 24.00), ("#3 LLM缓存", 19.64),
], Inches(4), Inches(5.3), Inches(5.5), Inches(1.5),
    "Top 3 ROI 分数对比", bar_color=C['a'])
add_figure_caption(s, "图 39：决策摘要 — 三改进跨维度均衡，平均 ROI 23.60")

# Slide: Long-term Roadmap
s = content_slide("长期路线图（Phase 1-3）", "40")
roadmap_phases = [
    ("Phase 1", "Week 1", "Top 3 + Quick Wins", "基础体验大幅提升", "🚀 启动"),
    ("Phase 2", "Week 2-3", "FDA API化 + WebSocket + 药品对比", "查询速度 55s→25s", "📋 规划中"),
    ("Phase 3", "Week 4+", "Redis全局 + CDN + Excel + 协作功能", "生产级稳定性", "🔮 远期"),
]
add_table_content(s, roadmap_phases, top=Inches(1.15))
phase_visual = [
    ("当前状态", 75),
    ("Phase 1 后", 55),
    ("Phase 2 后", 25),
    ("Phase 3 后", 15),
]
draw_bar_chart(s, phase_visual, Inches(0.4), Inches(4.5), Inches(5.5), Inches(1.8),
    "查询耗时优化轨迹（秒）", bar_color=C['primary'])
add_figure_caption(s, "图 40：三阶段优化路线图 — 累计潜在优化 67%-80%")
add_highlight_box(s, "Phase 1 完成后: 75s→25-55s (-27%~67%) | UX 评分 53→70+")

# Slide: Appendix
s = content_slide("附录 A: 分析团队与工具", "41")
add_table_content(s, [
    ["项目", "内容"],
    ["分析方法", "静态代码分析 + 架构审计 + 竞品对标 + 量化评分"],
    ["分析工具", "Trae IDE Codebase Search + Grep/Glob/Read"],
    ["评估模型", "三维加权评分（UX 40+30+30%）+ ROI 公式"],
    ["数据规模", "8 份报告 / 59 候选项 / 10,000+ 行代码审查"],
    ["QA 验证", "59/59 检查点通过（100%）| Critical 8/8 | QUAL 6/6 达标"],
    ["报告版本", "v1.0 Final | 2026-04-02 | high-roi-improvement-analysis spec"],
], top=Inches(1.15))
add_figure_caption(s, "图 41：分析团队、工具与方法论总结")

# --- Final: Thank You ---
title_slide("谢谢！", "PharmaIntel 高 ROI 功能改进方案 | 让我们开始行动 🚀")

# ============================================================
# SAVE OUTPUT
# ============================================================
output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(output_dir, exist_ok=True)
output_path = os.path.join(output_dir, "PharmaIntel_High_ROI_Professional.pptx")
prs.save(output_path)
print(f"PPT generated successfully! Total {len(prs.slides)} slides")
print(f"Saved to: {output_path}")
print(f"Figure count: {FIGURE_COUNTER[0]}")
