"use strict";
const fs = require("fs");
const path = require("path");
function fontCss() {
  const font = fs.readFileSync(path.join(__dirname, "fonts", "PretendardVariable.woff2"));
  const license = fs.readFileSync(path.join(__dirname, "fonts", "OFL.txt"), "utf8").replace(/\*\//g, "* /");
  return `/* Embedded Pretendard v1.3.9. ${license} */\n@font-face{font-family:Pretendard;src:url(data:font/woff2;base64,${font.toString("base64")}) format('woff2');font-weight:100 900;font-style:normal;font-display:block}body,body *,svg text,svg tspan{font-family:Pretendard,sans-serif!important}`;
}
// Independent video-reference layout. No E theme styles or fonts are inherited.
module.exports = { css: `
:root{color-scheme:light;--ink:#17151b;--muted:#65606c;--accent:#7950c6;--line:#302b35;--paper:#fff;--bg:#fff}
*{box-sizing:border-box}body{margin:0;background:#fff;color:var(--ink);font:16px/1.65 "Noto Serif KR","Batang","Times New Roman",serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:1140px;margin:0 auto;padding:24px 48px 40px;background:#fff}
.running-head{display:flex;justify-content:space-between;gap:16px;border-bottom:1px solid #29242e;font-size:12px;font-style:italic;padding-bottom:5px;letter-spacing:.02em}
.paper-title{text-align:center;margin:22px auto 14px;max-width:1000px;font-size:43px;line-height:1.2;font-weight:800;letter-spacing:-.04em}
.paper-subtitle{text-align:center;font-size:19px;font-weight:700;margin:8px 0 22px;letter-spacing:.015em}
.paper-hero{margin:18px 0 20px}.paper-hero figure{margin:0}.paper-hero .caption{font-size:12px;text-align:justify;margin:6px 0 0}
.paper-body{column-count:2;column-gap:34px;text-align:justify}.paper-body>h2{font-size:17px;font-variant:small-caps;border:0;margin:18px 0 6px;line-height:1.4;break-after:avoid;text-align:left}
.paper-body h3{font-size:15px;margin:16px 0 5px;break-after:avoid}.paper-body p{margin:0 0 10px}.paper-body p:first-child{margin-top:0}.paper-body strong{font-weight:800}
a{color:#65419f;text-underline-offset:3px}figure{margin:14px 0;break-inside:avoid}figure svg,figure img{display:block;width:100%;height:auto}figure svg{overflow:visible}.caption{font-size:12px;color:#48424e;line-height:1.5}
.tbl{overflow-x:auto;margin:12px 0;break-inside:avoid}table{width:100%;border-collapse:collapse;font:12px/1.5 "Malgun Gothic",sans-serif}th,td{padding:5px 6px;border-bottom:1px solid #c9c4cf;text-align:left;vertical-align:top}th{border-top:1px solid #302b35;background:transparent}.num{text-align:right}.meta{font-size:11px}.meta td:first-child{white-space:nowrap;font-weight:bold}
ul,ol{padding-left:19px;margin:8px 0 12px}li{margin:3px 0}code{font:12px/1.6 Consolas,monospace;background:#f4f0f8;padding:1px 3px}pre{white-space:pre-wrap;border:1px solid #ddd5e6;padding:9px;break-inside:avoid}pre code{background:none}hr{border:0;border-top:1px solid #aaa;margin:18px 0}
.paper-footer{margin-top:26px;border-top:1px solid #302b35;padding-top:5px;display:flex;justify-content:space-between;font-size:11px;color:#65606c}.motion-controls{justify-content:center}.motion-controls button{border:0!important;border-radius:0!important;padding:2px 8px!important;background:none!important;font-size:11px!important}.motion-controls{font-size:11px!important;margin:5px 0!important;color:#65606c}
@media(max-width:700px){main{padding:15px 18px}.paper-title{font-size:30px}.paper-subtitle{font-size:16px}.paper-body{column-count:1;font-size:16px}.running-head{font-size:10px}.paper-hero{overflow-x:auto}.paper-hero svg{min-width:650px}.paper-hero .caption{min-width:0}}
@media print{@page{size:A4;margin:12mm}main{padding:0;max-width:none}.paper-title{font-size:29px}.paper-body{font-size:10pt;column-gap:6mm}.running-head,.paper-footer{font-size:8pt}.motion-controls{display:none!important}}
`, fontCss };
