from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import inch, mm
from datetime import datetime
from pypdf import PdfReader, PdfWriter
import os
import tempfile

COLOR_PRIMARY = colors.HexColor("#4F46E5")   
COLOR_BG = colors.HexColor("#F8FAFC")        
COLOR_CARD = colors.white
COLOR_TEXT_MAIN = colors.HexColor("#0F172A") 
COLOR_TEXT_SUB = colors.HexColor("#64748B")  
COLOR_WARNING_BG = colors.HexColor("#FEF2F2") 
COLOR_WARNING_BORDER = colors.HexColor("#EF4444") 
COLOR_CODE_BOX = colors.HexColor("#F8F8F8")  

def export_recovery_codes_pdf(codes, out_path, pdf_password):
    """
    Create PREMIUM password-protected PDF containing recovery codes.
    """

    fd, temp_path = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)

    c = canvas.Canvas(temp_path, pagesize=A4)
    c.setTitle("Password_Vault Recovery Codes")
    width, height = A4
    
    c.setFillColor(COLOR_BG)
    c.rect(0, 0, width, height, fill=True, stroke=False)

    c.saveState()
    c.translate(width / 2, height / 2)
    c.rotate(45)
    c.setFillColor(colors.Color(0, 0, 0, alpha=0.02)) 
    c.setFont("Helvetica-Bold", 80)
    c.drawCentredString(0, 0, "Password_Vault 🔒")
    c.restoreState()
    
    card_width = width - (2 * inch)
    card_height = height - (2 * inch)
    card_x = 1 * inch
    card_y = 1 * inch
    
    c.setFillColor(colors.Color(0, 0, 0, alpha=0.05))
    c.roundRect(card_x + 5, card_y - 5, card_width, card_height, 15, fill=True, stroke=False)
    
    c.setFillColor(COLOR_CARD)
    c.roundRect(card_x, card_y, card_width, card_height, 15, fill=True, stroke=False)

    cursor_y = card_y + card_height - 50
    
    icon_path = os.path.join("assets", "icon.png")
    if os.path.exists(icon_path):
        c.drawImage(icon_path, card_x + 30, cursor_y - 18, width=36, height=36, mask='auto', preserveAspectRatio=True)
    
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 28)
    c.drawString(card_x + 80, cursor_y, "Password_Vault")
    
    cursor_y -= 25
    c.setFillColor(COLOR_TEXT_SUB)
    c.setFont("Helvetica", 14)
    c.drawString(card_x + 80, cursor_y, "Secure Account Recovery Codes")
    
    cursor_y -= 25
    c.setStrokeColor(colors.HexColor("#E2E8F0"))
    c.setLineWidth(1)
    c.line(card_x + 30, cursor_y, card_x + card_width - 30, cursor_y)
    
    cursor_y -= 30
    box_height = 80
    box_width = card_width - 60
    box_x = card_x + 30
    box_y = cursor_y - box_height
    
    c.setFillColor(COLOR_WARNING_BG)
    c.roundRect(box_x, box_y, box_width, box_height, 8, fill=True, stroke=False)
    
    c.setFillColor(COLOR_WARNING_BORDER)
    c.roundRect(box_x, box_y, 6, box_height, 2, fill=True, stroke=False)
    
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(box_x + 30, box_y + 55, "⚠️ IMPORTANT INSTRUCTIONS")
    
    c.setFillColor(COLOR_TEXT_MAIN) 
    c.setFont("Helvetica", 10)
    c.drawString(box_x + 30, box_y + 35, "• Each code can be used ONLY ONCE")
    c.drawString(box_x + 30, box_y + 20, "• Keep this document OFFLINE and secure")
    c.drawString(box_x + 30, box_y + 5,  "• Never share these codes with anyone")
    
    cursor_y = box_y - 35 # Tightened spacing


    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(card_x + 30, cursor_y, "Your Recovery Codes")
    
    c.setStrokeColor(COLOR_PRIMARY)
    c.setLineWidth(2)
    c.line(card_x + 30, cursor_y - 8, card_x + 70, cursor_y - 8)
    
    cursor_y -= 30
    
    col_width = (card_width - 70) / 2
    row_height = 42
    code_box_width = 190
    code_box_height = 38
    
    start_y = cursor_y - 10
    
    c.setFont("Courier-Bold", 17) 
    
    c.setLineWidth(1)
    c.setDash(4, 2) 
    
    for i, code in enumerate(codes):
        row = i // 2
        col = i % 2
        
        # Center the last code if it's alone in a row (e.g. 5th code)
        if i == len(codes) - 1 and len(codes) % 2 != 0:
            x_pos = (width - code_box_width) / 2
        else:
            x_pos = card_x + 35 + (col * (col_width + 10))
            
        y_pos = start_y - (row * (row_height + 15))
        
        c.setFillColor(COLOR_CODE_BOX) 
        c.setStrokeColor(colors.HexColor("#94A3B8")) 
        c.roundRect(x_pos, y_pos - 10, code_box_width, code_box_height, 6, fill=True, stroke=True)
        
        c.setFillColor(COLOR_TEXT_MAIN)
        
        tx = c.beginText()
        tx.setTextOrigin(x_pos + 42, y_pos) # Adjusted for courier
        tx.setFont("Courier-Bold", 17)
        tx.setCharSpace(0.5) # Professional spacing
        tx.textOut(code)
        c.drawText(tx)
        
    c.setDash([]) 
        
    last_code_y = start_y - ((len(codes) // 2) * (row_height + 15))
    cursor_y = card_y + 110
    
    c.setFillColor(colors.HexColor("#F0F9FF")) 
    c.roundRect(box_x, cursor_y, box_width, 60, 8, fill=True, stroke=False)
    
    c.setFillColor(COLOR_PRIMARY)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(box_x + 20, cursor_y + 38, "🔒 Security Notice")
    
    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica", 9)
    # Strong emphasis on the warning
    c.drawString(box_x + 20, cursor_y + 22, "Generated locally on your device. ")
    c.setFont("Helvetica-Bold", 9)
    c.drawString(box_x + 163, cursor_y + 22, "Screenshots are not recommended.")
    
    c.setFillColor(COLOR_TEXT_SUB)
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(box_x + 20, cursor_y + 8, "To use: Enter any code at the recovery screen instead of your OTP")

    c.setFillColor(COLOR_TEXT_MAIN)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(width / 2, card_y + 70, "🖨 Recommended: Print and store in a secure place")

    c.setStrokeColor(colors.HexColor("#E2E8F0"))
    c.setLineWidth(1)
    c.line(card_x + 30, card_y + 55, card_x + card_width - 30, card_y + 55)
    
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.setFont("Helvetica", 9) # Increased from 8
    date_str = datetime.utcnow().strftime("%d %b %Y • %H:%M UTC")
    c.drawCentredString(width / 2, card_y + 35, f"Generated on: {date_str} • Password_Vault v1.0")
    c.drawCentredString(width / 2, card_y + 20, "© 2026 Password_Vault Personal Security • Page 1 of 1")


    c.showPage()
    c.save()

    reader = PdfReader(temp_path)
    writer = PdfWriter()

    for page in reader.pages:
        writer.add_page(page)

    writer.encrypt(pdf_password)

    with open(out_path, "wb") as f:
        writer.write(f)

    os.remove(temp_path)
