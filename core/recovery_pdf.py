# core/recovery_pdf.py

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import inch, mm
from datetime import datetime
from pypdf import PdfReader, PdfWriter
import os
import tempfile

# 🎨 Color Palette
COLOR_PRIMARY = colors.HexColor("#4F46E5")   # Indigo
COLOR_BG = colors.HexColor("#F8FAFC")        # Light Slate
COLOR_CARD = colors.white
COLOR_TEXT_MAIN = colors.HexColor("#0F172A") # Dark Slate
COLOR_TEXT_SUB = colors.HexColor("#64748B")  # Muted Blue-Grey
COLOR_WARNING_BG = colors.HexColor("#FEF2F2") # Light Red
COLOR_WARNING_BORDER = colors.HexColor("#EF4444") # Red
COLOR_CODE_BOX = colors.HexColor("#F1F5F9")  # Very light grey

def export_recovery_codes_pdf(codes, out_path, pdf_password):
    """
    Create PREMIUM password-protected PDF containing recovery codes.
    """

    # ---- Step 1: Create temp PDF ----
    fd, temp_path = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)

    c = canvas.Canvas(temp_path, pagesize=A4)
    c.setTitle("Password_Vault Recovery Codes")
    width, height = A4
    
    # 1️⃣ Background Fill
    c.setFillColor(COLOR_BG)
    c.rect(0, 0, width, height, fill=True, stroke=False)

    # 🌊 WATERMARK (Background)
    c.saveState()
    c.translate(width / 2, height / 2)
    c.rotate(45)
    c.setFillColor(colors.Color(0, 0, 0, alpha=0.03)) # 3% Opacity
    c.setFont("Helvetica-Bold", 80)
    c.drawCentredString(0, 0, "Password_Vault 🔒")
    c.restoreState()
    
    # 2️⃣ White Card (Center)
    card_width = width - (2 * inch)
    card_height = height - (2 * inch)
    card_x = 1 * inch
    card_y = 1 * inch
    
    # Shadow (simple grey rect offset)
    c.setFillColor(colors.Color(0, 0, 0, alpha=0.05))
    c.roundRect(card_x + 5, card_y - 5, card_width, card_height, 15, fill=True, stroke=False)
    
    # Main Card
    c.setFillColor(COLOR_CARD)
    c.roundRect(card_x, card_y, card_width, card_height, 15, fill=True, stroke=False)

    # ================= HEADER =================
    cursor_y = card_y + card_height - 50
    
    # Icon (Larger & Bolder)
    icon_path = os.path.join("assets", "icon.png")
    if os.path.exists(icon_path):
        c.drawImage(icon_path, card_x + 30, cursor_y - 18, width=36, height=36, mask='auto', preserveAspectRatio=True)
    
    # Title (Bigger)
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 28)
    c.drawString(card_x + 80, cursor_y, "Password_Vault")
    
    cursor_y -= 25
    c.setFillColor(COLOR_TEXT_SUB)
    c.setFont("Helvetica", 14)
    c.drawString(card_x + 80, cursor_y, "Secure Account Recovery Codes")
    
    # Divider
    cursor_y -= 25
    c.setStrokeColor(colors.HexColor("#E2E8F0"))
    c.setLineWidth(1)
    c.line(card_x + 30, cursor_y, card_x + card_width - 30, cursor_y)
    
    # ================= WARNING BOX =================
    cursor_y -= 30
    box_height = 80
    box_width = card_width - 60
    box_x = card_x + 30
    box_y = cursor_y - box_height
    
    # Box BG
    c.setFillColor(COLOR_WARNING_BG)
    c.roundRect(box_x, box_y, box_width, box_height, 8, fill=True, stroke=False)
    
    # Left Border Accent (Thicker)
    c.setFillColor(COLOR_WARNING_BORDER)
    c.roundRect(box_x, box_y, 6, box_height, 2, fill=True, stroke=False)
    
    # Warning Content
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 12)
    # ALL CAPS + Alert Icon
    c.drawString(box_x + 30, box_y + 55, "⚠ IMPORTANT INSTRUCTIONS")
    
    c.setFillColor(COLOR_TEXT_MAIN) # Darker text for readability
    c.setFont("Helvetica", 10)
    c.drawString(box_x + 30, box_y + 35, "• Each code can be used ONLY ONCE")
    c.drawString(box_x + 30, box_y + 20, "• Keep this document OFFLINE and secure")
    c.drawString(box_x + 30, box_y + 5,  "• Never share these codes with anyone")
    
    cursor_y = box_y - 40


    # ================= CODES GRID =================
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(card_x + 30, cursor_y, "Your Recovery Codes")
    
    # Small divider under heading
    c.setStrokeColor(COLOR_PRIMARY)
    c.setLineWidth(2)
    c.line(card_x + 30, cursor_y - 8, card_x + 70, cursor_y - 8)
    
    cursor_y -= 30
    
    # Grid Setup
    col_width = (card_width - 70) / 2
    row_height = 42
    code_box_width = 190
    code_box_height = 38
    
    start_y = cursor_y - 10
    
    # Monospace with tracking/spacing
    # ReportLab doesn't have direct charSpace in canvas.drawString easily without textobject
    # But Courier is wide enough usually. We will use a textobject for charSpace if needed, 
    # or just rely on the box look. Let's stick to canvas for simplicity but use a good font key.
    c.setFont("Courier-Bold", 17) 
    
    c.setLineWidth(1)
    # Dashed border
    c.setDash(4, 2) 
    
    for i, code in enumerate(codes):
        # Calculate row/col
        row = i // 2
        col = i % 2
        
        x_pos = card_x + 35 + (col * (col_width + 10))
        y_pos = start_y - (row * (row_height + 15))
        
        # Code Box Container (Dashed + Contrast)
        c.setFillColor(colors.HexColor("#F1F5F9")) # Higher contrast
        c.setStrokeColor(colors.HexColor("#94A3B8")) # Darker border
        c.roundRect(x_pos, y_pos - 10, code_box_width, code_box_height, 6, fill=True, stroke=True)
        
        # Code Text
        c.setFillColor(COLOR_TEXT_MAIN)
        
        # Tracking simulation (manual spacing if needed, but Courier is fine)
        # Using textObject for charSpace
        tx = c.beginText()
        tx.setTextOrigin(x_pos + 45, y_pos) # Approx center adjustment
        tx.setFont("Courier-Bold", 17)
        tx.setCharSpace(1) # Subtle letter spacing
        tx.textOut(code)
        c.drawText(tx)
        
    c.setDash([]) # Reset dash
        
    last_code_y = start_y - ((len(codes) // 2) * (row_height + 15))


    # ================= SECURITY NOTICE =================
    cursor_y = card_y + 110
    
    c.setFillColor(colors.HexColor("#F0F9FF")) # Light Blue
    c.roundRect(box_x, cursor_y, box_width, 60, 8, fill=True, stroke=False)
    
    c.setFillColor(COLOR_PRIMARY)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(box_x + 20, cursor_y + 35, "🔒 Security Notice")
    
    c.setFillColor(COLOR_TEXT_SUB)
    c.setFont("Helvetica", 9)
    c.drawString(box_x + 20, cursor_y + 15, "Generated locally on your device. Screenshots are not recommended.")


    # ================= FOOTER =================
    # Print Note
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(width / 2, card_y + 70, "🖨 Recommended: Print and store in a secure place")

    c.setStrokeColor(colors.HexColor("#E2E8F0"))
    c.setLineWidth(1)
    c.line(card_x + 30, card_y + 55, card_x + card_width - 30, card_y + 55)
    
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.setFont("Helvetica", 8) # Smaller
    date_str = datetime.utcnow().strftime("%d %b %Y • %H:%M UTC")
    c.drawCentredString(width / 2, card_y + 35, f"Generated on: {date_str} • Password_Vault v1.0")
    c.drawCentredString(width / 2, card_y + 20, "© 2026 Password_Vault Personal Security • Page 1 of 1")


    c.showPage()
    c.save()

    # ---- Step 2: Encrypt PDF ----
    reader = PdfReader(temp_path)
    writer = PdfWriter()

    for page in reader.pages:
        writer.add_page(page)

    writer.encrypt(pdf_password)

    with open(out_path, "wb") as f:
        writer.write(f)

    os.remove(temp_path)
