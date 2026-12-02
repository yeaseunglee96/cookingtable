#!/usr/bin/env bash
# Runpod 자원 사용 기록. 2초마다 GPU·CPU·디스크를 CSV로 남긴다. 사용법: bash resource_watch.sh <출력.csv> &
# 열: epoch,gpu_util,gpu_mem_util,gpu_mem_mib,gpu_power_w,cpu_busy_pct,cpu_iowait_pct,cpu_max_core_pct,cores_over_90,load1,disk_read_mb_s,disk_write_mb_s,top_cmd,top_cmd_cpu
OUT=${1:-resource.csv}; INT=${2:-2}
echo "epoch,gpu_util,gpu_mem_util,gpu_mem_mib,gpu_power_w,cpu_busy_pct,cpu_iowait_pct,cpu_max_core_pct,cores_over_90,load1,disk_read_mb_s,disk_write_mb_s,top_cmd,top_cmd_cpu" > "$OUT"
snap() { grep -E '^cpu[0-9 ]' /proc/stat; }
disk() { awk '$3 !~ /^(loop|ram)/ && $3 ~ /^(nvme[0-9]+n[0-9]+|sd[a-z]+|vd[a-z]+)$/ {r+=$6; w+=$10} END {print r+0, w+0}' /proc/diskstats; }
A=$(snap); DA=$(disk)
while true; do
  sleep "$INT"
  B=$(snap); DB=$(disk)
  CPU=$(paste <(echo "$A") <(echo "$B") | awk 'BEGIN{OFS=","}
    { n=NF/2; t0=0;t1=0; for(i=2;i<=n;i++){t0+=$i; t1+=$(i+n)}; idle=($(5+n)+$(6+n))-($5+$6); dt=t1-t0; if(dt<=0)dt=1;
      busy=100*(dt-idle)/dt; if($1=="cpu"){tb=busy; tio=100*($(6+n)-$6)/dt} else {if(busy>mx)mx=busy; if(busy>=90)c90++} }
    END{printf "%.1f,%.1f,%.1f,%d", tb, tio, mx, c90}')
  GPU=$(nvidia-smi --query-gpu=utilization.gpu,utilization.memory,memory.used,power.draw --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d ' ')
  [ -z "$GPU" ] && GPU=",,,"
  LOAD=$(cut -d' ' -f1 /proc/loadavg)
  DISK=$(awk -v a="$DA" -v b="$DB" -v t="$INT" 'BEGIN{split(a,x," ");split(b,y," ");printf "%.1f,%.1f",(y[1]-x[1])*512/1e6/t,(y[2]-x[2])*512/1e6/t}')
  TOP=$(ps -eo comm,pcpu --sort=-pcpu --no-headers 2>/dev/null | head -1 | awk '{gsub(/,/,"",$1); print $1","$2}')
  [ -z "$TOP" ] && TOP=","
  echo "$(date +%s),$GPU,$CPU,$LOAD,$DISK,$TOP" >> "$OUT"; sync "$OUT" 2>/dev/null
  A=$B; DA=$DB
done
