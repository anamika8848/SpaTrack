import io
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from django.http import HttpResponse


def generate_invoice_pdf_response(invoice):
    """
    Renders a high-resolution, business-grade A4 Tax Invoice PDF using ReportLab.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    story = []
    styles = getSampleStyleSheet()

    # Custom Color Palette
    PRIMARY_BROWN = colors.HexColor('#3B2418')
    WARM_CREAM = colors.HexColor('#F2E8DA')
    SOFT_CREAM = colors.HexColor('#FAF6F0')
    GOLD_BEIGE = colors.HexColor('#B89564')
    LIGHT_BROWN = colors.HexColor('#C5A68A')
    TEXT_DARK = colors.HexColor('#222222')
    TEXT_MUTED = colors.HexColor('#666666')

    # Typography Styles
    style_brand = ParagraphStyle('Brand', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=22, textColor=PRIMARY_BROWN, leading=26)
    style_h2 = ParagraphStyle('H2', fontName='Helvetica-Bold', fontSize=12, textColor=PRIMARY_BROWN, leading=16)
    style_body = ParagraphStyle('Body', fontName='Helvetica', fontSize=9, textColor=TEXT_DARK, leading=13)
    style_muted = ParagraphStyle('Muted', fontName='Helvetica', fontSize=8, textColor=TEXT_MUTED, leading=11)
    style_th = ParagraphStyle('TH', fontName='Helvetica-Bold', fontSize=8, textColor=colors.white, leading=11)
    style_td = ParagraphStyle('TD', fontName='Helvetica', fontSize=8, textColor=TEXT_DARK, leading=11)
    style_td_bold = ParagraphStyle('TDBold', fontName='Helvetica-Bold', fontSize=8, textColor=PRIMARY_BROWN, leading=11)

    # 1. Header: Spa Info (Left) & Tax Invoice Title (Right)
    spa_info = f"""
    <b>{invoice.spa_name}</b><br/>
    {invoice.spa_address}<br/>
    Phone: {invoice.spa_phone} | Email: {invoice.spa_email}<br/>
    <b>GSTIN: {invoice.spa_gstin}</b>
    """
    inv_meta = f"""
    <font size=14 color="#3B2418"><b>TAX INVOICE</b></font><br/>
    <b>Invoice #:</b> {invoice.invoice_number}<br/>
    <b>Date:</b> {invoice.invoice_date.strftime('%d-%b-%Y')}<br/>
    <b>Status:</b> {invoice.payment_status}<br/>
    {f"<b>Appt Ref:</b> #{invoice.appointment.booking_reference}" if invoice.appointment else ""}
    """

    header_table = Table(
        [[Paragraph(spa_info, style_body), Paragraph(inv_meta, style_body)]],
        colWidths=[320, 200]
    )
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 14))

    # Divider
    story.append(HRFlowable(width="100%", thickness=1.5, color=GOLD_BEIGE, spaceAfter=14))

    # 2. Bill To Information Box
    cust_info = f"""
    <b>Billed To:</b><br/>
    <b>Client Name:</b> {invoice.customer_name}<br/>
    <b>Phone:</b> {invoice.customer_phone}<br/>
    <b>Email:</b> {invoice.customer_email or 'Not provided'}
    """
    cust_table = Table(
        [[Paragraph(cust_info, style_body)]],
        colWidths=[520]
    )
    cust_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), SOFT_CREAM),
        ('BOX', (0, 0), (-1, -1), 0.5, LIGHT_BROWN),
        ('PADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(cust_table)
    story.append(Spacer(1, 14))

    # 3. Itemized Treatments Table
    table_data = [
        [
            Paragraph('Treatment Service', style_th),
            Paragraph('Therapist', style_th),
            Paragraph('Dur.', style_th),
            Paragraph('MRP', style_th),
            Paragraph('Disc.', style_th),
            Paragraph('Taxable', style_th),
            Paragraph('Total (₹)', style_th),
        ]
    ]

    for item in invoice.items.all():
        table_data.append([
            Paragraph(item.service_name, style_td_bold),
            Paragraph(item.therapist_name, style_td),
            Paragraph(f"{item.duration_minutes}m", style_td),
            Paragraph(f"₹{item.original_price:.2f}", style_td),
            Paragraph(f"₹{item.discount:.2f}", style_td),
            Paragraph(f"₹{item.taxable_price:.2f}", style_td),
            Paragraph(f"₹{item.final_price:.2f}", style_td_bold),
        ])

    items_table = Table(table_data, colWidths=[150, 100, 45, 55, 50, 55, 65])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), PRIMARY_BROWN),
        ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
        ('ALIGN', (3, 1), (-1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, LIGHT_BROWN),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, SOFT_CREAM]),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 14))

    # 4. Totals & Tax Breakdown Box
    totals_data = [
        [Paragraph('Subtotal (Gross MRP):', style_body), Paragraph(f"₹{invoice.subtotal:.2f}", style_td_bold)],
        [Paragraph('Discounts / Savings:', style_body), Paragraph(f"-₹{invoice.discount:.2f}", style_body)],
        [Paragraph('Taxable Value:', style_body), Paragraph(f"₹{invoice.taxable_amount:.2f}", style_td_bold)],
        [Paragraph(f'CGST ({invoice.cgst_percentage}%):', style_body), Paragraph(f"₹{invoice.cgst_amount:.2f}", style_body)],
        [Paragraph(f'SGST ({invoice.sgst_percentage}%):', style_body), Paragraph(f"₹{invoice.sgst_amount:.2f}", style_body)],
        [Paragraph('<b>Grand Total:</b>', style_h2), Paragraph(f"<b>₹{invoice.grand_total:.2f}</b>", style_h2)],
        [Paragraph('Amount Paid:', style_body), Paragraph(f"₹{invoice.paid_amount:.2f}", style_td_bold)],
        [Paragraph('<b>Balance Outstanding:</b>', style_body), Paragraph(f"<b>₹{invoice.balance_amount:.2f}</b>", style_td_bold)],
    ]
    totals_table = Table(totals_data, colWidths=[140, 90])
    totals_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('LINEBELOW', (0, 4), (-1, 4), 0.5, LIGHT_BROWN),
        ('LINEBELOW', (0, 5), (-1, 5), 1.0, PRIMARY_BROWN),
    ]))

    payment_info = f"""
    <b>Payment Status:</b> {invoice.payment_status}<br/>
    <b>Settlement Modes:</b> {', '.join(set(p.get_payment_method_display() for p in invoice.payments.all())) or 'Pending Settlement'}<br/>
    """
    summary_wrapper = Table(
        [[Paragraph(payment_info, style_body), totals_table]],
        colWidths=[290, 230]
    )
    summary_wrapper.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BACKGROUND', (0, 0), (-1, -1), SOFT_CREAM),
        ('BOX', (0, 0), (-1, -1), 0.5, LIGHT_BROWN),
        ('PADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(summary_wrapper)
    story.append(Spacer(1, 16))

    # 5. Terms & Footer
    terms_text = f"""
    <b>Terms & Conditions:</b><br/>
    {invoice.terms_and_conditions.replace(chr(10), '<br/>')}<br/><br/>
    <i>{invoice.thank_you_message}</i>
    """
    story.append(Paragraph(terms_text, style_muted))

    # Build PDF
    doc.build(story)
    pdf = buffer.getvalue()
    buffer.close()

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Invoice-{invoice.invoice_number}.pdf"'
    response.write(pdf)
    return response
