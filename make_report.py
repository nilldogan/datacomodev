"""Build the six-page assignment report from the measured CSV files."""
import argparse
import csv
import html
import math
from collections import defaultdict
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Flowable, KeepTogether, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).parent
DATA = ROOT / "results" / "measurements.csv"
OUTPUT = ROOT / "output" / "pdf" / "report.pdf"
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
pdfmetrics.registerFont(TTFont("Arial", FONT))
pdfmetrics.registerFont(TTFont("Arial-Bold", BOLD))


class LinePlot(Flowable):
    def __init__(self, title, x_label, y_label, series, ticks, log2=False,
                 width=174*mm, height=68*mm):
        super().__init__()
        self.title, self.x_label, self.y_label = title, x_label, y_label
        self.series, self.ticks, self.log2 = series, ticks, log2
        self.width, self.height = width, height

    def draw(self):
        c = self.canv
        left, right, top, bottom = 19*mm, 5*mm, 12*mm, 14*mm
        pw, ph = self.width-left-right, self.height-top-bottom
        transform = (lambda x: math.log2(float(x))) if self.log2 else float
        xs = [transform(x) for x, _ in self.ticks]
        xmin, xmax = min(xs), max(xs)
        if xmin == xmax:
            xmax += 1
        ys = [float(y) for _, points in self.series for _, y in points
              if y is not None and math.isfinite(float(y))]
        ymax = max(ys, default=1.0) * 1.12
        ymax = ymax if ymax > 0 else 1.0
        x = lambda value: left + (transform(value)-xmin)/(xmax-xmin)*pw
        y = lambda value: bottom + float(value)/ymax*ph
        c.setFont("Arial-Bold", 10)
        c.drawCentredString(self.width/2, self.height-8*mm, self.title)
        c.setStrokeColor(colors.HexColor("#dddddd"))
        c.setFont("Arial", 7)
        for i in range(5):
            val = ymax*i/4
            yy = y(val)
            c.line(left, yy, left+pw, yy)
            c.setFillColor(colors.black)
            c.drawRightString(left-2*mm, yy-2, f"{val:.3g}")
        c.setStrokeColor(colors.black)
        c.line(left, bottom, left, bottom+ph)
        c.line(left, bottom, left+pw, bottom)
        for val, label in self.ticks:
            xx = x(val)
            c.line(xx, bottom, xx, bottom-2*mm)
            c.drawCentredString(xx, bottom-5*mm, str(label))
        c.setFont("Arial", 8)
        c.drawCentredString(left+pw/2, 1.5*mm, self.x_label)
        c.saveState()
        c.translate(4*mm, bottom+ph/2)
        c.rotate(90)
        c.drawCentredString(0, 0, self.y_label)
        c.restoreState()
        palette = [colors.HexColor(v) for v in
                   ("#1769aa", "#d1495b", "#2a9d8f", "#ed9b40", "#7251b5", "#555555")]
        legend_x, legend_y = left+2*mm, self.height-14*mm
        c.setFont("Arial", 7)
        for si, (label, points) in enumerate(self.series):
            color = palette[si % len(palette)]
            c.setStrokeColor(color)
            c.setFillColor(color)
            c.setLineWidth(1.4)
            previous = None
            for xv, yv in points:
                if yv is None or not math.isfinite(float(yv)):
                    previous = None
                    continue
                current = (x(xv), y(yv))
                if previous:
                    c.line(previous[0], previous[1], current[0], current[1])
                c.circle(current[0], current[1], 1.4, stroke=0, fill=1)
                previous = current
            lx = legend_x + (si % 3)*54*mm
            ly = legend_y - (si // 3)*4*mm
            c.line(lx, ly, lx+5*mm, ly)
            c.drawString(lx+6*mm, ly-2, label)


def load_rows():
    with DATA.open(newline="") as f:
        return [{**row, "window": int(row["window"]), "loss": float(row["loss"]),
                 "seed": int(row["seed"]), "throughput_kbps": float(row["throughput_kbps"]),
                 "retx_per_delivered_packet": float(row["retx_per_delivered_packet"])}
                for row in csv.DictReader(f)]


def mean(rows, field):
    values = [float(r[field]) for r in rows if r.get(field) not in (None, "")]
    return sum(values)/len(values) if values else 0.0


def styled_table(data, widths):
    table = Table(data, repeatRows=1, colWidths=widths)
    table.setStyle(TableStyle([("FONTNAME", (0,0),(-1,-1),"Arial"),
                               ("FONTSIZE", (0,0),(-1,-1),7),
                               ("BACKGROUND", (0,0),(-1,0),colors.HexColor("#e8edf2")),
                               ("GRID", (0,0),(-1,-1),0.35,colors.HexColor("#b8c0c8")),
                               ("ALIGN", (1,1),(-1,-1),"RIGHT"),
                               ("VALIGN", (0,0),(-1,-1),"MIDDLE"),
                               ("BOTTOMPADDING", (0,0),(-1,-1),4),
                               ("TOPPADDING", (0,0),(-1,-1),4)]))
    return table


def page_chrome(canvas, doc):
    canvas.saveState()
    canvas.setFont("Arial", 8)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawString(18*mm, 12*mm, "Reliable Data Transfer over UDP")
    canvas.drawRightString(A4[0]-18*mm, 12*mm, f"{doc.page}")
    canvas.restoreState()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--student1", default="[Name]")
    parser.add_argument("--id1", default="[student number]")
    parser.add_argument("--student2", default="[Name]")
    parser.add_argument("--id2", default="[student number]")
    args = parser.parse_args()
    students = html.escape(f"Students: {args.student1} ({args.id1}) and {args.student2} ({args.id2})")
    rows = load_rows()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Title2", fontName="Arial-Bold", fontSize=19,
                              leading=23, alignment=TA_CENTER, spaceAfter=8*mm))
    styles.add(ParagraphStyle(name="H1x", fontName="Arial-Bold", fontSize=13,
                              leading=16, spaceBefore=3*mm, spaceAfter=2*mm))
    styles.add(ParagraphStyle(name="Bodyx", fontName="Arial", fontSize=9.2,
                              leading=12.5, spaceAfter=2.3*mm))
    styles.add(ParagraphStyle(name="Smallx", fontName="Arial", fontSize=8,
                              leading=10, spaceAfter=1.2*mm))
    styles.add(ParagraphStyle(name="CodeX", fontName="Courier", fontSize=7.3,
                              leading=9, leftIndent=4*mm, spaceAfter=1.5*mm))
    story = []
    story += [Paragraph("Reliable Data Transfer over UDP", styles["Title2"]),
              Paragraph("Data Communication and Computer Networks - Programming Assignment 1", styles["Bodyx"]),
              Paragraph(students, styles["Bodyx"]),
              Paragraph("1. Design", styles["H1x"]),
              Paragraph("Packets use the required 10-byte network-order header and up to 1000 bytes of payload. The 16-bit one's-complement checksum covers the header and payload; the receiver silently rejects malformed or corrupted packets. A seeded random channel can drop, corrupt, or delay each outgoing UDP datagram. Part 1 tests cover pack/parse consistency, detection of every single-bit change in a sample packet, and an approximately 20% drop rate over 10,000 sends.", styles["Bodyx"]),
              Paragraph("Stop-and-Wait uses alternating sequence numbers 0 and 1. The sender keeps one data packet in flight and retransmits it after timeout. The receiver delivers only the expected sequence number, but acknowledges a duplicate so the sender can stop retrying. FIN and FINACK close the transfer.", styles["Bodyx"]),
              Paragraph("Go-Back-N keeps up to N packets outstanding and uses a single timer for the oldest unacknowledged packet. The receiver accepts only its next in-order packet and sends a cumulative ACK for the last packet delivered. A timeout retransmits all outstanding packets.", styles["Bodyx"]),
              Paragraph("Selective Repeat keeps one logical timer per unacknowledged packet. The receiver acknowledges packets individually, buffers in-window packets that arrive out of order, and writes them only when the missing earlier packet arrives. It also acknowledges duplicates from the immediately preceding window.", styles["Bodyx"]),
              Paragraph("2. Protocol questions", styles["H1x"]),
              Paragraph("Question 2.1 - duplicate packet", styles["H1x"]),
              Paragraph("The receiver delivered DATA 1 but its ACK was lost. The sender therefore retransmitted DATA 1. The receiver did not deliver the payload a second time; it sent ACK 1 again so the sender could advance.", styles["Bodyx"]),
              Paragraph("4.889 RECV DATA 1<br/>4.889 DELIVER DATA 1<br/>4.889 DROP ACK 1<br/>5.106 RECV DATA 1<br/>5.106 SEND ACK 1", styles["CodeX"]),
              Paragraph("Question 3.1 - why GBN needs N &lt; 2^k", styles["H1x"]),
              Paragraph("With k=2, the sequence space is 0,1,2,3. If N=4, the receiver can advance through all four numbers and return to expecting 0. A delayed duplicate of the first DATA 0 is then indistinguishable from the new DATA 0, so it can be delivered twice. Keeping N at most 2^k-1 leaves a sequence number outside the current window to distinguish old data.", styles["Bodyx"]),
              PageBreak()]

    story += [Paragraph("Question 4.1 - SR window-size dilemma", styles["H1x"]),
              Paragraph("For k=3, sequence numbers are 0 through 7. The safe Selective Repeat window is at most 4. With N=5 the sender and receiver windows overlap in sequence space. In the failing run, DATA 0 had already been delivered in the prior cycle. A retransmitted old DATA 0 then fell inside the receiver's current window after its base advanced to 5; the receiver buffered it and later delivered it as new data.", styles["Bodyx"]),
              Paragraph("Sender log: 0.872 TIMEOUT DATA 0; 0.872 RESEND DATA 0<br/>Receiver log: 5.355 RECV DATA 0; 5.355 BUFFER DATA 0; 5.356 DELIVER DATA 5; 5.356 DELIVER DATA 6; 5.356 DELIVER DATA 7; 5.356 DELIVER DATA 0", styles["CodeX"]),
              Paragraph("The N=4 transfer matched the source SHA-256. The N=5 transfer had the same byte count but a different SHA-256. This is the reason for the SR constraint N &le; 2^(k-1).", styles["Bodyx"]),
              Paragraph("3. Measurements", styles["H1x"]),
              Paragraph("Each data point is the mean of three seeds, using a 2 MB random file, 20 ms maximum random delay in both directions, and a 0.2 s fixed timeout. Loss probability is the same on sender and receiver. Each successful run was checked byte-for-byte. The CSV includes per-run retransmissions divided by the number of delivered data packets.", styles["Bodyx"])]

    p_values = [0, .01, .05, .1, .2]
    loss_series = []
    summary_rows = [["Loss", "SW kbps", "GBN kbps", "SR kbps", "SW retx/pkt", "GBN retx/pkt", "SR retx/pkt"]]
    for proto in ("sw", "gbn", "sr"):
        points = []
        for p in p_values:
            subset = [r for r in rows if r["proto"] == proto and r["loss"] == p and
                      (proto == "sw" or r["window"] == 16)]
            points.append((p, mean(subset, "throughput_kbps")))
        loss_series.append((proto.upper(), points))
    for p in p_values:
        vals = []
        for proto in ("sw", "gbn", "sr"):
            subset = [r for r in rows if r["proto"] == proto and r["loss"] == p and
                      (proto == "sw" or r["window"] == 16)]
            vals.extend([f"{mean(subset, 'throughput_kbps'):.1f}",
                         f"{mean(subset, 'retx_per_delivered_packet'):.2f}"])
        summary_rows.append([f"{p:.2f}", vals[0], vals[2], vals[4], vals[1], vals[3], vals[5]])
    story.append(LinePlot("Mean throughput versus loss", "Loss probability p",
                          "Throughput (kbps)", loss_series,
                          [(p, f"{p:g}") for p in p_values]))
    table = Table(summary_rows, repeatRows=1, colWidths=[15*mm, 22*mm, 22*mm, 22*mm, 25*mm, 25*mm, 25*mm])
    table.setStyle(TableStyle([("FONTNAME", (0,0),(-1,-1),"Arial"),
                               ("FONTSIZE", (0,0),(-1,-1),7),
                               ("BACKGROUND", (0,0),(-1,0),colors.HexColor("#e8edf2")),
                               ("GRID", (0,0),(-1,-1),0.35,colors.HexColor("#b8c0c8")),
                               ("ALIGN", (1,1),(-1,-1),"RIGHT"),
                               ("VALIGN", (0,0),(-1,-1),"MIDDLE"),
                               ("BOTTOMPADDING", (0,0),(-1,-1),4),
                               ("TOPPADDING", (0,0),(-1,-1),4)]))
    story += [table, Spacer(1, 2*mm),
              Paragraph("Stop-and-Wait falls as loss rises because a lost data packet or ACK leaves the sender waiting for timeout before it can make progress. Go-Back-N can repeat a whole outstanding run after one gap, while Selective Repeat retains correctly received packets and retries only missing packets. Here the random delay itself also reorders datagrams, so GBN can spend time recovering even at p=0; this is visible in the measured no-loss point.", styles["Bodyx"]),
              PageBreak()]

    windows = [1, 2, 4, 8, 16, 32, 64]
    window_series = []
    window_rows = [["N", "GBN kbps", "GBN retx/pkt", "SR kbps", "SR retx/pkt"]]
    window_data = {}
    for proto in ("gbn", "sr"):
        pts=[]
        for n in windows:
            sub=[r for r in rows if r["proto"]==proto and r["loss"]==.05 and r["window"]==n]
            value = mean(sub,"throughput_kbps") if sub else None
            window_data[(proto, n)] = (value, mean(sub,"retx_per_delivered_packet") if sub else None)
            pts.append((n, value))
        window_series.append((proto.upper(),pts))
    for n in windows:
        gbn=[r for r in rows if r["proto"]=="gbn" and r["loss"]==.05 and r["window"]==n]
        sr=[r for r in rows if r["proto"]=="sr" and r["loss"]==.05 and r["window"]==n]
        g, s = window_data[("gbn", n)], window_data[("sr", n)]
        window_rows.append([str(n),
                            f"{g[0]:.1f}" if g[0] is not None else "not run",
                            f"{g[1]:.2f}" if g[1] is not None else "—",
                            f"{s[0]:.1f}" if s[0] is not None else "not run",
                            f"{s[1]:.2f}" if s[1] is not None else "—"])
    measured_gbn={n:v[0] for (proto,n),v in window_data.items() if proto=="gbn" and v[0] is not None}
    measured_sr={n:v[0] for (proto,n),v in window_data.items() if proto=="sr" and v[0] is not None}
    if len(measured_gbn) == len(windows) and len(measured_sr) == len(windows):
        peak_sr=max(measured_sr.values())
        near_peak=[n for n in windows if measured_sr[n] >= .95*peak_sr]
        sr_plateau=min(near_peak) if near_peak else windows[-1]
        peak_gbn_n=max(measured_gbn,key=measured_gbn.get)
        window_explanation=(f"Selective Repeat reaches at least 95% of its measured peak by N={sr_plateau}. The bandwidth-delay product is the number of packets the path can carry during one RTT, approximately (rate x RTT) / 8000 for 1000-byte packets. The measured GBN peak occurs at N={peak_gbn_n}; random delay creates reordering, so larger windows can cause more retransmissions.")
    else:
        window_explanation=(f"Only N={', '.join(map(str, sorted(measured_gbn)))} was measured for both protocols in this experiment. The remaining requested window sizes (4, 8, 32, and 64) are marked not run; therefore this partial sweep cannot identify the bandwidth-delay product or a saturation point. The measured values show the behavior for the completed windows only.")
    story += [Paragraph("Throughput versus window size (p=0.05)", styles["H1x"]),
              LinePlot("Window size comparison", "Window size N (log2 scale)",
                       "Throughput (kbps)", window_series, [(n,str(n)) for n in windows], log2=True),
              styled_table(window_rows, [18*mm,31*mm,35*mm,31*mm,35*mm]),
              Paragraph(window_explanation, styles["Bodyx"]),
              Paragraph("Stop-and-Wait utilization at p=0", styles["H1x"])]
    sw0=[r for r in rows if r["proto"]=="sw" and r["loss"]==0]
    sr0=[r for r in rows if r["proto"]=="sr" and r["loss"]==0 and r["window"]==16]
    size=2_000_000
    packets=(size+999)//1000
    rtt=mean(sw0,"time_seconds")/packets
    rate=mean(sr0,"throughput_kbps")*1000
    tx_time=8000/rate if rate else 0
    predicted=tx_time/(rtt+tx_time) if rtt+tx_time else 0
    measured=mean(sw0,"throughput_kbps")/mean(sr0,"throughput_kbps") if mean(sr0,"throughput_kbps") else 0
    story.append(Paragraph(f"At p=0, the mean Stop-and-Wait transfer time per 1000-byte packet estimates RTT as {rtt*1000:.2f} ms (the FIN exchange contributes less than one packet interval). Using the measured Selective Repeat N=16 throughput as the local push-rate estimate R={rate/1_000_000:.3f} Mbps gives L/R={tx_time*1000:.2f} ms for L=8000 bits. The formula predicts U=(L/R)/(RTT+L/R)={predicted:.3f}; measured Stop-and-Wait throughput divided by Selective Repeat throughput is {measured:.3f}. The comparison is approximate because the local UDP socket and timer implementation do not provide a separately configured physical link rate.", styles["Bodyx"]))
    story.append(PageBreak())

    story += [Paragraph("4. Adaptive timeout bonus", styles["H1x"]),
              Paragraph("For Go-Back-N, RTT samples are taken only for packets that were acknowledged without retransmission (Karn's rule). EstimatedRTT and DevRTT use alpha=0.125 and beta=0.25; the timeout is EstimatedRTT + 4*DevRTT. After a timeout it backs off, and later clean RTT samples update it again. The plot uses a one-packet window and 200 KB probe so the measured delay changes are easy to see.", styles["Bodyx"])]
    bonus_path=ROOT/"bonus_timeout.csv"
    if bonus_path.exists():
        with bonus_path.open(newline="") as f:
            bonus=list(csv.DictReader(f))
        delays=sorted({int(r["delay_ms"]) for r in bonus})
        bonus_series=[]
        for field,label in (("rtt_seconds","Mean RTT"),("timeout_seconds","Mean RTO")):
            pts=[]
            for delay in delays:
                values=[float(row[field]) for row in bonus if int(row["delay_ms"])==delay]
                pts.append((delay, sum(values)/len(values) if values else None))
            bonus_series.append((label,pts))
        story.append(LinePlot("Mean RTT and adaptive timeout", "Configured one-way delay (ms)",
                              "Seconds", bonus_series,
                              [(d,str(d)) for d in delays]))
    else:
        story.append(Paragraph("Run bonus_timeout_plot.py to generate the timeout trace and plot.", styles["Bodyx"]))
    story += [Paragraph("The timeout increases when measured RTT rises and settles as the estimator receives more clean samples. A larger timeout than RTT is expected because the deviation term adds a safety margin. Retransmitted packets are excluded from RTT estimation, so timeout events do not feed ambiguous samples back into the estimator.", styles["Bodyx"]),
              Paragraph("Reproduction", styles["H1x"]),
              Paragraph("README.txt contains the exact receiver and sender commands for each protocol. run_experiments.py regenerates the 2 MB input, performs all requested three-seed runs, verifies each output, writes the per-run CSV, and creates both throughput plots. The bonus_timeout_plot.py command records its RTT and timeout trace separately from the assignment event log.", styles["Bodyx"]),
              Paragraph("References: Kurose and Ross, Computer Networking: A Top-Down Approach, Sections 3.4 and 3.5 as cited in the assignment handout.", styles["Smallx"]),
              Paragraph("Before submission, replace both student name and number fields and review the explanations against the code and your own run logs.", styles["Smallx"])]

    doc=SimpleDocTemplate(str(OUTPUT),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,
                          topMargin=16*mm,bottomMargin=18*mm,title="Reliable Data Transfer over UDP")
    doc.build(story,onFirstPage=page_chrome,onLaterPages=page_chrome)
    print(OUTPUT)


if __name__ == "__main__":
    main()
