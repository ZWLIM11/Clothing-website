from io import BytesIO
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader, simpleSplit
from django.http import FileResponse
from .models import money


def pdf(o, kind, obj):
    stream = BytesIO()
    c = Canvas(stream, pagesize=(595, 842))
    y = 780

    def write(value, size=11):
        nonlocal y
        for s in simpleSplit(str(value), "Helvetica", size, 495):
            if y < 60:
                c.showPage()
                y = 780
            c.setFont("Helvetica", size)
            c.drawString(48, y, s)
            y -= size + 8

    write(f"{kind.title()}   /   {o.ref}", 19)
    if kind in ["quote", "invoice"]:
        d = obj.snapshot
        write(d["seller"], 14)
        write(d["contact"])
        write(d["company"])
        write(d["address"])
        write(f"Quote revision {obj.revision}   |   Issued {obj.created.date()}")
        write(
            f"Valid through {obj.expiry}"
            if kind == "quote"
            else f"Invoice INV-{o.ref}   |   Accepted {obj.accepted_at.date()}"
        )
        for l in d["lines"]:
            write(l["name"], 13)
            write(l["spec"])
            write(f"{l['qty']} x {money(l['price'])}     {money(l['total'])}")
        for k, v in d["extras"].items():
            write(k.title() + "   " + money(v))
        write("Total   " + money(obj.amount), 15)
        write("Deposit   " + money(obj.deposit))
        if kind == "invoice":
            write("Balance   " + money(o.balance))
        write(d["terms"])
    elif kind == "job":
        write("Verify the current release online before starting work.")
        write(o.slot)
        write(o.sample)
        write(o.promised)
        for l in o.lines.all():
            write(f"{l.qty} x {l.name}", 14)
            write(l.spec)
            if l.proof:
                write(f"Approved proof v{l.proof.revision}   " + l.proof.spec)
                if y < 230:
                    c.showPage()
                    y = 780
                with l.proof.image.open() as proof_file:
                    c.drawImage(
                        ImageReader(proof_file),
                        48,
                        y - 190,
                        220,
                        185,
                        preserveAspectRatio=True,
                        mask="auto",
                    )
                y -= 205
    else:
        write(f"Delivery order DO-{obj.pk}")
        write(o.company)
        write(o.address)
        write(obj.tracking)
        write(f"{obj.qty} x {obj.line.name}")
        write(obj.line.spec)
        write("Received by ____________________")
    c.save()
    stream.seek(0)
    return FileResponse(stream, as_attachment=True, filename=f"{kind}-{o.ref}.pdf")
