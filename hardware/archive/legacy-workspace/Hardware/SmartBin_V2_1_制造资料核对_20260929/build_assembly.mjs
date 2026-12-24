import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';
const root=path.dirname(fileURLToPath(import.meta.url));
const data=JSON.parse(await fs.readFile(path.join(root,'checks/assembly_data.json'),'utf8'));
const dest=path.join(root,'outputs','smartbin_v21_20260929');
await fs.mkdir(dest,{recursive:true});
const jobs=[
 {key:'smt_bom',name:'SMT_BOM_84件_21种规格_待选料.xlsx',sheet:'SMT_BOM',cols:['Comment','Designator','Footprint','Quantity','Manufacturer Part','LCSC Part #'],widths:[29,52,52,12,30,20]},
 {key:'smt_pnp',name:'SMT坐标_仅顶层84件_mm.xlsx',sheet:'PickAndPlace',cols:['Designator','Mid X','Mid Y','Layer','Rotation'],widths:[18,18,18,14,16]},
 {key:'tht_bom',name:'插件清单_24件_待确认代焊.xlsx',sheet:'THT',cols:['Designator','Value','Footprint','Quantity'],widths:[18,32,78,12]}
];
for(const job of jobs){
 const wb=Workbook.create();const sh=wb.worksheets.add(job.sheet);const rows=data[job.key];
 const matrix=[job.cols,...rows.map(r=>job.cols.map(k=>r[k]??''))];
 const last=String.fromCharCode(64+job.cols.length),n=matrix.length;
 sh.getRange(`A1:${last}${n}`).values=matrix;
 sh.showGridLines=false;sh.freezePanes.freezeRows(1);
 sh.getRange(`A1:${last}${n}`).format={font:{name:'Arial',size:10},rowHeight:24,verticalAlignment:'center'};
 sh.getRange(`A1:${last}1`).format={fill:'#243E59',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},rowHeight:29};
 job.widths.forEach((w,i)=>{const c=String.fromCharCode(65+i);sh.getRange(`${c}1:${c}${n}`).format.columnWidth=w;});
 for(let i=2;i<=n;i++)if(i%2===0)sh.getRange(`A${i}:${last}${i}`).format.fill='#F0F4F8';
 if(job.key==='smt_bom'){
  sh.getRange(`B2:C${n}`).format.wrapText=true;sh.getRange(`A2:F${n}`).format.rowHeight=43;
  sh.getRange(`D2:D${n}`).setNumberFormat('0');sh.getRange(`F2:F${n}`).format.fill='#FFF2CC';
  sh.getRange(`E2:E${n}`).format.horizontalAlignment='center';
  for(let i=0;i<rows.length;i++)if(rows[i].Designator.length>65)sh.getRange(`A${i+2}:F${i+2}`).format.rowHeight=61;
 }else if(job.key==='smt_pnp'){
  sh.getRange(`B2:C${n}`).setNumberFormat('0.000');sh.getRange(`E2:E${n}`).setNumberFormat('0');
  sh.getRange(`D2:D${n}`).format.horizontalAlignment='center';
 }else{sh.getRange(`C2:C${n}`).format.wrapText=true;sh.getRange(`A2:D${n}`).format.rowHeight=43;}
 wb.recalculate();
 const check=await wb.inspect({kind:'table',range:`${job.sheet}!A1:${last}5`,tableMaxRows:5,tableMaxCols:job.cols.length,maxChars:1400});
 console.log(job.key,check.ndjson);
 const view=await wb.render({sheetName:job.sheet,range:`A1:${last}${Math.min(n,26)}`,scale:1,format:'png'});
 await fs.writeFile(path.join(root,'checks',job.key+'.png'),new Uint8Array(await view.arrayBuffer()));
 await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(dest,job.name));
}
for(const side of ['top','bottom'])await sharp(path.join(root,'checks',`CAM_${side}.svg`),{density:180}).png().toFile(path.join(root,'checks',`CAM_${side}.png`));
console.log('OUTPUT',dest);
