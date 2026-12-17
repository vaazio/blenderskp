"""Single viewport footer for instructions and live measurements."""


def draw(skp, width, rect, text):
    # SketchUp 2027 Status Bar: #FFFFFF footer + #F1F1F6 Measurements box
    rect(0, 0, width, 27, (1.0, 1.0, 1.0, 1.0))
    rect(0, 26, width, 1, (0.78, 0.788, 0.82, 1.0))
    size = min(200, width*.46)
    left = width-size-5
    hint = skp.vcb_hint
    if skp.active_tool == 'SELECT':
        hint = 'Click or drag to select objects. Shift = Add/Subtract. Ctrl = Add. Shift + Ctrl = Subtract.'
    text(hint, 10, 9, left-130)
    title = 'Measurements' if skp.active_tool == 'SELECT' else skp.vcb_label or 'Measurements'
    text(title, left-112, 9, 106, True)
    border = (0.00, 0.373, 0.620, 1.0) if skp.vcb_buffer else (0.72, 0.73, 0.76, 1.0)
    rect(left, 3, size, 20, (0.945, 0.945, 0.965, 1.0), border)
    text(skp.vcb_buffer+'|' if skp.vcb_buffer else skp.vcb_value, left+6, 9, size-10)
