import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.core.celery_app import celery_app
# Ensure this matches where your settings are imported from!
from app.core.config import Settings 

setting = Settings()

def generate_invoice_pdf(order_id: int, customer_name: str, total_amount: float, items: list) -> str:
    """Requirement 1: Generates a simple PDF invoice using ReportLab."""
    pdf_dir = Path("upload/invoices")
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = pdf_dir / f"invoice_order_{order_id}.pdf"
    
    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, 750, "NEXAMARKET INVOICE")
    
    c.setFont("Helvetica", 12)
    c.drawString(50, 720, f"Order ID: #{order_id}")
    c.drawString(50, 700, f"Customer: {customer_name}")
    
    y = 650
    c.drawString(50, y, "Items Purchased:")
    y -= 20
    for item in items:
        c.drawString(70, y, f"- {item['name']} (x{item['quantity']}): {item['price']} NGN")
        y -= 20
        
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y - 20, f"Total Amount Paid: {total_amount} NGN")
    c.save()
    
    return str(pdf_path)


@celery_app.task(name="tasks.process_order_notifications")
def process_order_notifications(order_id: int, customer_email: str, customer_name: str, total_amount: float, items: list, vendor_emails: list):
    """Requirement 2 & 3: Background processing for invoice creation and email distribution using your working SMTP pipeline."""
    
    # 1. Generate the physical PDF
    pdf_path = generate_invoice_pdf(order_id, customer_name, total_amount, items)
    
    try:
        # Establish connection exactly how your working function does it
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(setting.MAIL_USERNAME, setting.MAIL_PASSWORD)
            
            # --- EMAIL 1: TO CUSTOMER WITH ATTACHMENT ---
            msg_customer = MIMEMultipart()
            msg_customer['From'] = setting.MAIL_USERNAME
            msg_customer['To'] = customer_email
            msg_customer['Subject'] = f"Your NexaMarket Order Placement Confirmation - #{order_id}"
            
            customer_html = f"""
            <html>
                <body>
                    <h2>Thank you for your order, {customer_name}!</h2>
                    <p>Your order <strong>#{order_id}</strong> has been successfully placed.</p>
                    <p><strong>Total Paid:</strong> {total_amount} NGN</p>
                    <p>Please find your official sales invoice attached to this email.</p>
                </body>
            </html>
            """
            msg_customer.attach(MIMEText(customer_html, 'html'))
            
            # Read and append the PDF attachment to the customer's email payload
            with open(pdf_path, "rb") as attachment:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(attachment.read())
                encoders.encode_base64(part)
                part.add_header("Content-Disposition", f"attachment; filename=invoice_{order_id}.pdf")
                msg_customer.attach(part)
                
            server.send_message(msg_customer)
            print(f"Checkout invoice email dispatched to customer: {customer_email}")
            
            # --- EMAIL 2: TO EACH INVOLVED VENDOR ---
            for vendor_email in vendor_emails:
                msg_vendor = MIMEMultipart()
                msg_vendor['From'] = setting.MAIL_USERNAME
                msg_vendor['To'] = vendor_email
                msg_vendor['Subject'] = f"[New Order Received] Order reference #{order_id} - NexaMarket Vendor"
                
                vendor_html = f"""
                <html>
                    <body>
                        <h2>Hello NexaMarket Vendor,</h2>
                        <p>You have received a new customer order (Reference ID: <strong>#{order_id}</strong>).</p>
                        <p>Please log in to your vendor dashboard management interface immediately to coordinate packaging and fulfill shipping logistics.</p>
                    </body>
                </html>
                """
                msg_vendor.attach(MIMEText(vendor_html, 'html'))
                
                server.send_message(msg_vendor)
                print(f"Order alert notification dispatched to vendor: {vendor_email}")
                
    except Exception as e:
        print(f"Checkout background task execution failed for order {order_id}: {str(e)}")

@celery_app.task(name="tasks.process_cancellation_notifications")
def process_cancellation_notifications(order_id: int, customer_email: str, customer_name: str, items: list, vendor_emails: list):
    """Handles background email alerts for order cancellations."""
    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(setting.MAIL_USERNAME, setting.MAIL_PASSWORD)
            
            # --- EMAIL TO CUSTOMER ---
            msg_customer = MIMEMultipart()
            msg_customer['From'] = setting.MAIL_USERNAME
            msg_customer['To'] = customer_email
            msg_customer['Subject'] = f"Order #{order_id} Cancelled Successfully - NexaMarket"
            
            customer_html = f"""
            <html>
                <body>
                    <h2>Hello {customer_name},</h2>
                    <p>Your order <strong>#{order_id}</strong> has been cancelled as requested.</p>
                    <p>If a payment was processed, your refund is being automatically initiated.</p>
                </body>
            </html>
            """
            msg_customer.attach(MIMEText(customer_html, 'html'))
            server.send_message(msg_customer)
            
            # --- EMAILS TO VENDORS ---
            for vendor_email in vendor_emails:
                msg_vendor = MIMEMultipart()
                msg_vendor['From'] = setting.MAIL_USERNAME
                msg_vendor['To'] = vendor_email
                msg_vendor['Subject'] = f"[Order Cancellation] Order #{order_id} has been cancelled"
                
                vendor_html = f"""
                <html>
                    <body>
                        <h2>Hello NexaMarket Vendor,</h2>
                        <p>Please note that customer order <strong>#{order_id}</strong> has been cancelled.</p>
                        <p><strong>Action Required:</strong> Do not pack or ship any items associated with this order reference. The inventory has been returned to your store listing.</p>
                    </body>
                </html>
                """
                msg_vendor.attach(MIMEText(vendor_html, 'html'))
                server.send_message(msg_vendor)
                
    except Exception as e:
        print(f"Cancellation alert pipeline failed for order {order_id}: {str(e)}")

@celery_app.task(name="tasks.send_status_update_email")
def send_status_update_email(customer_email: str, order_id: int, new_status: str):
    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(setting.MAIL_USERNAME, setting.MAIL_PASSWORD)
            
            msg = MIMEMultipart()
            msg['From'] = setting.MAIL_USERNAME
            msg['To'] = customer_email
            msg['Subject'] = f"Order #{order_id} Update: {new_status.upper()} - NexaMarket"
            
            html = f"""
            <html>
                <body>
                    <h3>Good news!</h3>
                    <p>Your NexaMarket order <strong>#{order_id}</strong> has been updated to: <strong>{new_status}</strong></p>
                    <p>Log in to your account dashboard to track your package delivery progress live.</p>
                </body>
            </html>
            """
            msg.attach(MIMEText(html, 'html'))
            server.send_message(msg)
    except Exception as e:
        print(f"Status update email failed for order {order_id}: {e}")