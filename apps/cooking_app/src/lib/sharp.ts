// How sharp a picture is (S15P31E109-342): variance of a 4-neighbour Laplacian on its grey values.
// A blurred frame has soft edges, so the filter output varies little; a crisp one varies a lot.
export function laplacianVariance(img: { data: Uint8ClampedArray | number[]; width: number; height: number }): number {
  const { data, width: w, height: h } = img;
  const grey = (x: number, y: number) => { const i = (y * w + x) * 4; return 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]; };
  let n = 0, sum = 0, sq = 0;
  for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
    const l = grey(x - 1, y) + grey(x + 1, y) + grey(x, y - 1) + grey(x, y + 1) - 4 * grey(x, y);
    n++; sum += l; sq += l * l;
  }
  return n ? sq / n - (sum / n) ** 2 : 0;
}
