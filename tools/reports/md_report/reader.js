"use strict";

// Method-reading variant of the shared P renderer. Content and motion remain
// shared; only the reading layout changes. No external fonts or scripts.
module.exports = { css: `
body{font-size:17px;line-height:1.9;color:#202124;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:820px;padding:56px 30px 100px}
.running-head{font-style:normal;border:0;color:#6b6f74;font-size:12px;letter-spacing:.03em;padding:0}
.paper-title{text-align:left;max-width:none;margin:32px 0 18px;font-size:clamp(30px,4vw,42px);line-height:1.35;letter-spacing:-.035em}
.paper-subtitle{text-align:left;color:#696d72;font-size:14px;font-weight:500;margin:0 0 42px;letter-spacing:0}
.paper-hero{margin:32px 0 40px}.paper-hero .caption{text-align:left;line-height:1.6}
.paper-body{column-count:1;text-align:left}
.paper-body>h2{font-size:26px;line-height:1.4;margin:64px 0 22px;letter-spacing:-.025em;font-variant:normal}
.paper-body h3{font-size:20px;line-height:1.45;margin:42px 0 16px}
.paper-body p{margin:0 0 22px}.paper-body ul,.paper-body ol{margin:0 0 24px;padding-left:24px}
.paper-body li{margin:8px 0}.paper-body figure{margin:32px 0 12px}
.paper-body .tbl{margin:24px 0 32px}.paper-body table{font-size:14px;line-height:1.65}
.paper-body th,.paper-body td{padding:10px 12px}.paper-body pre{overflow-x:auto;white-space:pre-wrap;overflow-wrap:anywhere;padding:16px}
.paper-body a{color:#305997;text-decoration:underline;text-underline-offset:.18em}
.paper-footer{margin-top:72px;padding-top:16px;border-color:#dedede}
@media(max-width:700px){main{padding:32px 22px 72px}body{font-size:16px;line-height:1.85}.paper-title{font-size:29px;margin:24px 0 14px}.paper-subtitle{margin-bottom:30px}.paper-body{font-size:16px}.paper-body>h2{font-size:23px;margin:50px 0 18px}.paper-body h3{font-size:19px;margin:34px 0 14px}.paper-body p{margin-bottom:20px}.paper-hero{overflow-x:auto}.paper-hero svg{min-width:0}.paper-body .tbl{overflow-x:auto}}
@media print{main{padding:0}.paper-body{column-count:1;font-size:11pt}.paper-title{text-align:left}.paper-body>h2{margin-top:24px}}
` };
