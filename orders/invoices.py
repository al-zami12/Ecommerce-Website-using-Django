"""PDF invoices for paid orders, drawn with ReportLab.

Amounts are written as "BDT 1,250.00" rather than with the taka sign: the
built-in PDF fonts have no glyph for it, and embedding a font for one
character is not worth the file size.
"""

from io import BytesIO

from django.conf import settings
from django.utils.html import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ACCENT = colors.HexColor('#1f4e79')
SHOP_NAME = 'Online Shop'


def _money(amount):
    return f'{settings.CURRENCY_CODE} {amount:,.2f}'


def render_invoice(order):
    """Return the invoice for `order` as PDF bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f'Invoice for order #{order.id}', author=SHOP_NAME)
    styles = getSampleStyleSheet()
    body = styles['BodyText']
    small = ParagraphStyle('small', parent=body, fontSize=8.5, textColor=colors.HexColor('#555555'))
    heading = ParagraphStyle('heading', parent=styles['Title'], alignment=0, textColor=ACCENT, spaceAfter=2)

    story = [
        Paragraph(SHOP_NAME, heading),
        Paragraph(f'Invoice for order #{order.id}', styles['Heading2']),
        Paragraph(f'Ordered {order.created:%d %B %Y}'
                  + (f' &middot; Paid {order.paid_at:%d %B %Y}' if order.paid_at else ''), small),
        Spacer(1, 6 * mm),
    ]

    # Paragraph text is ReportLab's mini-HTML: escape anything a customer or admin typed.
    billed = [escape(order.user.full_name), escape(order.user.email)]
    deliver = [escape(line) for line in order.shipping_lines()] or ['-']
    story.append(Table(
        [[Paragraph('<b>Billed to</b>', body), Paragraph('<b>Deliver to</b>', body)],
         [Paragraph('<br/>'.join(billed), body), Paragraph('<br/>'.join(deliver), body)]],
        colWidths=[87 * mm, 87 * mm], style=[('VALIGN', (0, 0), (-1, -1), 'TOP')],
    ))
    story.append(Spacer(1, 8 * mm))

    rows = [['Item', 'Qty', 'Unit price', 'Amount']]
    for item in order.items.all():
        rows.append([Paragraph(escape(item.description), body), str(item.quantity), _money(item.price),
                     _money(item.get_cost())])
    rows.append(['', '', 'Subtotal', _money(order.get_subtotal)])
    if order.discount:
        rows.append(['', '', f'Coupon ({order.discount}% off)', f'-{_money(order.get_discount())}'])
    rows.append(['', '', 'Total paid', _money(order.get_total_price)])

    totals_from = len(rows) - (3 if order.discount else 2)
    table = Table(rows, colWidths=[86 * mm, 14 * mm, 37 * mm, 37 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), ACCENT),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 1), (-1, totals_from - 1), 0.25, colors.HexColor('#cccccc')),
        ('LINEABOVE', (2, -1), (-1, -1), 1, ACCENT),
        ('FONTNAME', (2, -1), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story += [table, Spacer(1, 10 * mm),
              Paragraph(f'Status: {order.get_status_display()}. Thank you for shopping with us.', small)]

    doc.build(story)
    return buffer.getvalue()
