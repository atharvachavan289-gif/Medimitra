/**
 * Renders an element to a multi-page A4 PDF. The page is captured as an image so that
 * every script (Devanagari, Tamil, Malayalam, ...) looks exactly as on screen.
 * The original export squeezed everything onto one page and cut off long reports.
 */
export async function exportElementToPdf(element, filename) {
  // Loaded only when someone exports, so the first page load stays small.
  const [{ default: html2canvas }, { default: jsPDF }] = await Promise.all([import("html2canvas"), import("jspdf")]);
  const canvas = await html2canvas(element, {
    scale: 2, useCORS: true, logging: false, backgroundColor: "#ffffff",
    // Lay the report out as on a normal desktop window, whatever the real window size is
    // (a narrow window or open DevTools used to cut the left side off).
    windowWidth: 1100,
    onclone: (doc) => {
      doc.querySelectorAll(".table-wrap").forEach((el) => { el.style.overflow = "visible"; });
      // a closed <details> paints its hidden text on top of the next row
      doc.querySelectorAll("details").forEach((d) => d.setAttribute("open", ""));
    },
  });
  const pdf = new jsPDF("p", "mm", "a4");
  const pageW = pdf.internal.pageSize.getWidth();
  const pageH = pdf.internal.pageSize.getHeight();
  const margin = 8;
  const usableW = pageW - margin * 2;
  const usableH = pageH - margin * 2;
  const pxPerMm = canvas.width / usableW;
  const slicePx = Math.floor(usableH * pxPerMm);

  let offset = 0;
  let page = 0;
  while (offset < canvas.height) {
    const h = Math.min(slicePx, canvas.height - offset);
    const slice = document.createElement("canvas");
    slice.width = canvas.width;
    slice.height = h;
    slice.getContext("2d").drawImage(canvas, 0, offset, canvas.width, h, 0, 0, canvas.width, h);
    if (page > 0) pdf.addPage();
    pdf.addImage(slice.toDataURL("image/jpeg", 0.92), "JPEG", margin, margin, usableW, h / pxPerMm);
    offset += h;
    page += 1;
  }
  pdf.save(filename);
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
