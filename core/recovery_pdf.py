from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import inch, mm
from reportlab.lib.utils import ImageReader
from datetime import datetime, timezone
from pypdf import PdfReader, PdfWriter
import os, tempfile, math
from io import BytesIO

# ── Palette ──────────────────────────────────────────────────────────────────
C_BG           = colors.HexColor("#0F1117")   # deep dark background
C_CARD         = colors.HexColor("#1A1D2E")   # card surface
C_CARD2        = colors.HexColor("#141622")   # slightly darker card accent
C_BORDER       = colors.HexColor("#2A2D45")   # card border
C_PRIMARY      = colors.HexColor("#6366F1")   # indigo accent
C_PRIMARY2     = colors.HexColor("#8B5CF6")   # violet gradient end
C_TEAL         = colors.HexColor("#06B6D4")   # teal accent
C_GREEN        = colors.HexColor("#10B981")   # green for security
C_RED          = colors.HexColor("#EF4444")   # danger
C_RED_BG       = colors.HexColor("#1F0A0A")   # danger bg
C_BLUE_BG      = colors.HexColor("#0A1628")   # info bg
C_TEXT         = colors.HexColor("#F1F5F9")   # primary text
C_TEXT_SUB     = colors.HexColor("#94A3B8")   # secondary text
C_TEXT_MUTED   = colors.HexColor("#475569")   # muted text
C_CODE_BG      = colors.HexColor("#0D1117")   # code box bg
C_CODE_BORDER  = colors.HexColor("#30363D")   # code box border
C_GOLD         = colors.HexColor("#F59E0B")   # gold for important


def _grad_rect(c, x, y, w, h, c1, c2, steps=40, vertical=True):
    """Draw a smooth gradient rectangle."""
    for i in range(steps):
        t = i / steps
        r = c1.red   + (c2.red   - c1.red)   * t
        g = c1.green + (c2.green - c1.green) * t
        b = c1.blue  + (c2.blue  - c1.blue)  * t
        c.setFillColor(colors.Color(r, g, b))
        if vertical:
            slice_h = h / steps
            c.rect(x, y + i * slice_h, w, slice_h + 0.5, fill=True, stroke=False)
        else:
            slice_w = w / steps
            c.rect(x + i * slice_w, y, slice_w + 0.5, h, fill=True, stroke=False)


def _rounded_rect_with_border(c, x, y, w, h, r, fill_color, border_color, border_width=1):
    c.setFillColor(fill_color)
    c.setStrokeColor(border_color)
    c.setLineWidth(border_width)
    c.roundRect(x, y, w, h, r, fill=True, stroke=True)


def _draw_shield(c, cx, cy, size=24):
    """Draw a simple shield shape."""
    c.setFillColor(C_PRIMARY)
    c.setStrokeColor(C_PRIMARY2)
    c.setLineWidth(1)
    path = c.beginPath()
    path.moveTo(cx, cy + size)
    path.lineTo(cx + size * 0.7, cy + size * 0.6)
    path.lineTo(cx + size * 0.7, cy - size * 0.2)
    path.lineTo(cx, cy - size * 0.8)
    path.lineTo(cx - size * 0.7, cy - size * 0.2)
    path.lineTo(cx - size * 0.7, cy + size * 0.6)
    path.close()
    c.drawPath(path, fill=True, stroke=True)


def export_recovery_codes_pdf(codes, out_path, pdf_password):
    """Create an AES-256 encrypted recovery-code PDF via private temp files."""
    if not pdf_password:
        raise ValueError("A PDF password is required")

    fd, temp_path = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    try:
        _write_recovery_codes_pdf(codes, out_path, pdf_password, temp_path)
    finally:
        try:
            os.remove(temp_path)
        except FileNotFoundError:
            pass


def export_emergency_kit_pdf(secret_text, out_path, pdf_password):
    """Write an AES-256 encrypted Emergency Kit PDF without writing plaintext to disk."""
    from core.utils import is_master_password_acceptable

    if not isinstance(pdf_password, str) or not is_master_password_acceptable(pdf_password):
        raise ValueError("Choose a strong PDF password that meets the app's master-password rules")

    plain_pdf = BytesIO()
    output_dir = os.path.dirname(os.path.abspath(out_path))
    fd, encrypted_path = tempfile.mkstemp(suffix=".pdf", dir=output_dir)
    os.close(fd)
    try:
        c = canvas.Canvas(plain_pdf, pagesize=A4)
        width, height = A4
        c.setTitle("Password Vault Emergency Kit")
        c.setAuthor("Password Vault")
        c.setFont("Helvetica-Bold", 20)
        c.drawCentredString(width / 2, height - 100, "Password Vault Emergency Kit")
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(width / 2, height - 150, "Keep this key private and store it safely.")
        c.setFont("Courier-Bold", 16)
        c.drawCentredString(width / 2, height - 210, secret_text)
        c.setFont("Helvetica", 10)
        c.drawCentredString(width / 2, height - 250,
                            "Required with your master password on a new or reset computer.")
        c.save()

        reader = PdfReader(BytesIO(plain_pdf.getvalue()))
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        writer.add_metadata({"/Title": "Password Vault Emergency Kit"})
        writer.encrypt(pdf_password, algorithm="AES-256")
        with open(encrypted_path, "wb") as output_file:
            writer.write(output_file)
        os.replace(encrypted_path, out_path)
    finally:
        plain_pdf.close()
        try:
            os.remove(encrypted_path)
        except FileNotFoundError:
            pass


def _write_recovery_codes_pdf(codes, out_path, pdf_password, temp_path):

    c = canvas.Canvas(temp_path, pagesize=A4)
    c.setTitle("Password Vault — Recovery Codes")
    c.setAuthor("Password Vault v1.0")
    c.setSubject("Secure Account Recovery Codes")

    W, H = A4  # 595 x 842 pts

    # ── Full page dark background ─────────────────────────────────────────────
    _grad_rect(c, 0, 0, W, H,
               colors.HexColor("#0A0C14"),
               colors.HexColor("#131629"),
               steps=60, vertical=True)

    # ── Subtle grid pattern overlay ───────────────────────────────────────────
    c.setStrokeColor(colors.Color(1, 1, 1, alpha=0.02))
    c.setLineWidth(0.3)
    grid = 28
    for gx in range(0, int(W) + grid, grid):
        c.line(gx, 0, gx, H)
    for gy in range(0, int(H) + grid, grid):
        c.line(0, gy, W, gy)

    # ── Watermark ─────────────────────────────────────────────────────────────
    c.saveState()
    c.translate(W / 2, H / 2)
    c.rotate(35)
    c.setFillColor(colors.Color(0.4, 0.35, 0.9, alpha=0.04))
    c.setFont("Helvetica-Bold", 72)
    c.drawCentredString(0, 0, "PASSWORD VAULT")
    c.restoreState()

    # ── Main card ─────────────────────────────────────────────────────────────
    pad = 36
    card_x = pad
    card_y = pad
    card_w = W - 2 * pad
    card_h = H - 2 * pad

    # Card shadow
    c.setFillColor(colors.Color(0.25, 0.22, 0.85, alpha=0.15))
    c.roundRect(card_x + 6, card_y - 6, card_w, card_h, 18, fill=True, stroke=False)

    # Card background
    _rounded_rect_with_border(c, card_x, card_y, card_w, card_h, 18,
                               C_CARD, C_BORDER, 1.5)

    # Top accent gradient bar
    # Draw gradient line at top of card, slightly inset to respect rounded corners
    _grad_rect(c, card_x + 18, card_y + card_h - 6, card_w - 36, 4,
               C_PRIMARY, C_TEAL, steps=60, vertical=False)

    inner_x  = card_x + 32
    inner_w  = card_w - 64
    cursor_y = card_y + card_h - 44

    # ── Header section ────────────────────────────────────────────────────────
    # App icon (if exists)
    try:
        from core.app_context import get_resource_path
        icon_path = get_resource_path(os.path.join("assets", "app_icon_sharp.png"))
        if not os.path.exists(icon_path):
            icon_path = get_resource_path(os.path.join("assets", "icon.png"))
    except ImportError:
        icon_path = os.path.join("assets", "app_icon_sharp.png")

    if os.path.exists(icon_path):
        try:
            from PIL import Image
            from reportlab.lib.utils import ImageReader
            img = Image.open(icon_path)
            img.thumbnail((128, 128), Image.Resampling.LANCZOS)
            c.drawImage(ImageReader(img), inner_x, cursor_y - 12,
                        width=40, height=40, mask='auto', preserveAspectRatio=True)
        except Exception:
            c.drawImage(icon_path, inner_x, cursor_y - 12,
                        width=40, height=40, mask='auto', preserveAspectRatio=True)
        title_x = inner_x + 52
    else:
        # Draw shield placeholder
        _draw_shield(c, inner_x + 20, cursor_y, size=18)
        title_x = inner_x + 52

    # App name gradient text (simulate with two-tone)
    c.setFillColor(C_TEXT)
    c.setFont("Helvetica-Bold", 26)
    c.drawString(title_x, cursor_y + 8, "Password Vault")

    c.setFillColor(C_TEXT_SUB)
    c.setFont("Helvetica", 11)
    c.drawString(title_x, cursor_y - 10, "Secure Account Recovery Codes")

    # Verified badge
    badge_x = card_x + card_w - 125
    _rounded_rect_with_border(c, badge_x, cursor_y - 6, 115, 22, 11,
                               colors.HexColor("#0A2010"),
                               C_GREEN, 1)
    c.setFillColor(C_GREEN)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(badge_x + 57.5, cursor_y + 2, "✓ VERIFIED SECURE")

    cursor_y -= 38

    # Divider
    _grad_rect(c, inner_x, cursor_y, inner_w, 1,
               C_PRIMARY, colors.HexColor("#1A1D2E"), steps=40, vertical=False)

    cursor_y -= 22

    # ── Warning box ───────────────────────────────────────────────────────────
    warn_h = 78
    top_box_y = cursor_y - warn_h
    _rounded_rect_with_border(c, inner_x, top_box_y, inner_w, warn_h, 10,
                              C_RED_BG, C_RED, 1.5)

    # Red left stripe (inset vertically to not spill over rounded corners)
    c.setFillColor(C_RED)
    c.roundRect(inner_x, top_box_y + 8, 4, warn_h - 16, 2, fill=True, stroke=False)

    c.setFillColor(C_RED)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(inner_x + 18, cursor_y - 16, "⚠  IMPORTANT INSTRUCTIONS")

    c.setFillColor(C_TEXT)
    c.setFont("Helvetica", 9.5)
    c.drawString(inner_x + 18, cursor_y - 32, "•  Each code can be used ONLY ONCE — treat like a password")
    c.drawString(inner_x + 18, cursor_y - 47, "•  Store this document OFFLINE in a secure location")
    c.drawString(inner_x + 18, cursor_y - 62, "•  Never share, screenshot, or email these codes to anyone")

    cursor_y -= warn_h + 24

    # ── Section title ─────────────────────────────────────────────────────────
    c.setFillColor(C_TEXT)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(inner_x, cursor_y, "Your Recovery Codes")

    # Underline accent
    _grad_rect(c, inner_x, cursor_y - 6, 120, 2,
               C_PRIMARY, C_TEAL, steps=30, vertical=False)

    c.setFillColor(C_TEXT_SUB)
    c.setFont("Helvetica", 9)
    c.drawRightString(inner_x + inner_w, cursor_y,
                      f"{len(codes)} codes  •  Use any one to recover access")

    cursor_y -= 28

    # ── Code boxes grid ───────────────────────────────────────────────────────
    cols      = 2
    box_w     = (inner_w - 14) / 2
    box_h     = 46
    gap_x     = 14
    gap_y     = 12
    rows      = math.ceil(len(codes) / cols)

    for i, code in enumerate(codes):
        row = i // cols
        col = i % cols

        # Center last code if odd count
        if i == len(codes) - 1 and len(codes) % 2 != 0:
            bx = inner_x + (inner_w - box_w) / 2
        else:
            bx = inner_x + col * (box_w + gap_x)

        by = cursor_y - row * (box_h + gap_y) - box_h

        # Box shadow
        c.setFillColor(colors.Color(0.24, 0.22, 0.85, alpha=0.18))
        c.roundRect(bx + 3, by - 3, box_w, box_h, 8, fill=True, stroke=False)

        # Box background
        _rounded_rect_with_border(c, bx, by, box_w, box_h, 8,
                                   C_CODE_BG, C_CODE_BORDER, 1)

        # Left accent stripe gradient
        _grad_rect(c, bx, by + 8, 3, box_h - 16,
                   C_PRIMARY, C_TEAL, steps=10, vertical=True)

        # Index number
        c.setFillColor(C_TEXT_MUTED)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(bx + 12, by + box_h - 14, f"#{i+1:02d}")

        # Code text — monospace, prominent
        c.setFillColor(C_TEXT)
        tx = c.beginText()
        tx.setTextOrigin(bx + 32, by + box_h / 2 - 7)
        tx.setFont("Courier-Bold", 18)
        tx.setCharSpace(1.5)
        tx.textOut(code)
        c.drawText(tx)

        # Dashed bottom border accent
        c.setStrokeColor(colors.Color(0.38, 0.36, 0.95, alpha=0.3))
        c.setLineWidth(0.5)
        c.setDash(3, 3)
        c.line(bx + 8, by + 2, bx + box_w - 8, by + 2)
        c.setDash([])

    cursor_y -= rows * (box_h + gap_y) + 10

    # ── Security notice box ───────────────────────────────────────────────────
    notice_h = 76
    footer_h = 70   # space needed for footer below notice
    # Dynamic: place notice just below codes, but never overlap footer
    notice_y = max(card_y + footer_h + 4, cursor_y - notice_h - 12)

    _rounded_rect_with_border(c, inner_x, notice_y, inner_w, notice_h, 10,
                               C_BLUE_BG, C_TEAL, 1)

    # Teal left stripe (inset vertically to not spill over rounded corners)
    c.setFillColor(C_TEAL)
    c.roundRect(inner_x, notice_y + 8, 4, notice_h - 16, 2, fill=True, stroke=False)

    c.setFillColor(C_TEAL)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(inner_x + 16, notice_y + notice_h - 20, "■  Security Notice")

    c.setFillColor(C_TEXT)
    c.setFont("Helvetica", 9)
    c.drawString(inner_x + 16, notice_y + notice_h - 38,
                 "Generated locally on your device — never transmitted online.")

    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(C_GOLD)
    c.drawString(inner_x + 16, notice_y + notice_h - 54,
                 "Screenshots are not recommended. Print and store in a secure place.")

    c.setFillColor(C_TEXT_SUB)
    c.setFont("Helvetica-Oblique", 8.5)
    c.drawString(inner_x + 16, notice_y + notice_h - 68,
                 "To use: Enter any code at the recovery screen instead of your OTP")

    # ── Footer ────────────────────────────────────────────────────────────────
    # Divider
    _grad_rect(c, inner_x, card_y + 52, inner_w, 1,
               colors.HexColor("#1A1D2E"), C_BORDER, steps=30, vertical=False)

    # Print recommendation
    c.setFillColor(C_TEXT_SUB)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(W / 2, card_y + 38, "■  Recommended: Print and store in a physically secure location")

    # Metadata
    date_str = datetime.now(timezone.utc).strftime("%d %B %Y  •  %H:%M UTC")
    c.setFillColor(C_TEXT_MUTED)
    c.setFont("Helvetica", 8)
    c.drawCentredString(W / 2, card_y + 22,
                        f"Generated: {date_str}  •  Password Vault v1.0")
    c.drawCentredString(W / 2, card_y + 10,
                        "© 2026 Password Vault Personal Security  •  Page 1 of 1")

    c.showPage()
    c.save()

    # ── Encrypt PDF ───────────────────────────────────────────────────────────
    output_dir = os.path.dirname(os.path.abspath(out_path))
    fd, encrypted_temp_path = tempfile.mkstemp(suffix=".pdf", dir=output_dir)
    os.close(fd)
    try:
        reader = PdfReader(temp_path)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        writer.encrypt(pdf_password, algorithm="AES-256")
        with open(encrypted_temp_path, "wb") as output_file:
            writer.write(output_file)
        os.replace(encrypted_temp_path, out_path)
    finally:
        try:
            os.remove(encrypted_temp_path)
        except FileNotFoundError:
            pass
