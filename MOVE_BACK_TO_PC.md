# ขั้นตอนย้ายบอทกลับจากโน้ตบุ๊กมา PC เดิม

> สร้างไว้เมื่อ 12 ธ.ค. 2026 สำหรับย้ายเครื่องในอนาคต — เปิดไฟล์นี้แล้วทำตามทีละข้อได้เลย
> **กฎเหล็ก:** ห้ามเปิดบอท 2 เครื่องพร้อมกันด้วย Telegram session เดียวกัน เด็ดขาด (เสี่ยง session โดนเตะ `AUTH_KEY_DUPLICATED` ทั้งคู่)

## ข้อมูลเครื่องปัจจุบัน

| เครื่อง | ที่เก็บโปรเจกต์ | หมายเหตุ |
|---|---|---|
| PC เดิม (ปลายทางตอนย้ายกลับ) | `D:\Project\Auto Redeem` | มี shortcut `Auto Redeem` ที่ Desktop, Autostart ถูกถอดออกไว้แล้ว |
| โน้ตบุ๊ก (ต้นทาง) | `C:\Users\Watashi Boy\Desktop\AutoRedeem` | Windows 10 22H2, เป็นเครื่องหลักที่รันอยู่ปัจจุบัน |
| โค้ดบน GitHub | `https://github.com/watashiboy/AutoRedeem.git` | มีเฉพาะโค้ด ไม่รวม `.env` / session / ฐานข้อมูล |

## ไฟล์ที่ต้องเอากลับ (อย่างเดียวที่จำเป็น)

จากโน้ตบุ๊ก → ทับตำแหน่งเดียวกันที่ PC เดิม:

```text
Desktop\AutoRedeem\.env                          → D:\Project\Auto Redeem\.env
Desktop\AutoRedeem\sessions\monitor.session      → D:\Project\Auto Redeem\sessions\
Desktop\AutoRedeem\sessions\monitor.session-journal (ถ้ามี) → D:\Project\Auto Redeem\sessions\
Desktop\AutoRedeem\data\vouchers.sqlite3         → D:\Project\Auto Redeem\data\
```

ไม่ต้องเอา: โฟลเดอร์ `.venv` (สร้างใหม่/ใช้ของ PC เดิมได้เลย), โค้ดโปรแกรม (ถ้าโน้ตบุ๊กไม่ได้แก้โค้ดเพิ่ม), `__pycache__`
เอาแถมได้ถ้าต้องการ: `logs\monitor.log` (ประวัติไว้ดูย้อนหลังเท่านั้น)

> ความปลอดภัย: ไฟล์กลุ่มนี้คือกุญแจบัญชี Telegram — ห้าม commit ขึ้น GitHub, ห้ามส่งในแชท, ห้ามวางในโฟลเดอร์ที่ sync ขึ้นคลาวด์

---

## ขั้นตอนการย้าย

### Step 1: หยุดบอทบนโน้ตบุ๊กให้สนิทก่อน

- [ ] ที่หน้าต่าง PowerShell ของบอทบนโน้ตบุ๊ก กด `Ctrl+C` จนหน้าต่างปิดเอง
- [ ] เช็กว่าไม่มีตัวค้าง:

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' }
```

คำสั่งต้องไม่มีผลลัพธ์ออกมา — ห้ามก๊อบ session/ฐานข้อมูลขณะที่บอทยังทำงาน

### Step 2: ถอด Autostart บนโน้ตบุ๊ก

- [ ] ที่โน้ตบุ๊ก กด `Win+R` พิมพ์ `shell:startup`
- [ ] ลบไฟล์ shortcut `Auto Redeem.lnk` ทิ้ง

ขั้นนี้กันไม่ให้โน้ตบุ๊กเปิดบอทกลับมาเองตอนรีบูตแล้วชนกับฝั่ง PC

### Step 3: สำรองสถานะชุดปัจจุบันบน PC เดิม (กันพลาด)

ที่ PowerShell บน PC เดิม รัน:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$bak = "D:\backup-autoredeem-$stamp"
New-Item -ItemType Directory -Force "$bak\sessions", "$bak\data" | Out-Null
Copy-Item -LiteralPath 'D:\Project\Auto Redeem\.env' -Destination $bak -Force
Copy-Item -LiteralPath 'D:\Project\Auto Redeem\sessions\monitor.session' -Destination "$bak\sessions\" -Force
Copy-Item -LiteralPath 'D:\Project\Auto Redeem\data\vouchers.sqlite3' -Destination "$bak\data\" -Force
```

โฟลเดอร์สำรองเก็บไว้นอกโปรเจกต์แบบนี้แหละ อย่าวางไว้ในโฟลเดอร์โปรเจกต์

### Step 4: ก๊อบไฟล์จากโน้ตบุ๊กมาทับที่ PC เดิม

- [ ] เสียบ USB ที่โน้ตบุ๊ก ก๊อบไฟล์ตามตารางด้านบน
- [ ] เสียบ USB ที่ PC เดิม วางทับตำแหน่งเดียวกัน (ตอบ Yes ในหน้าต่างแทนที่ไฟล์)
- [ ] เช็กขนาด/เวลาล่าสุดบน PC เดิม:

```powershell
Get-ChildItem 'D:\Project\Auto Redeem\.env', 'D:\Project\Auto Redeem\sessions\monitor.session', 'D:\Project\Auto Redeem\data\vouchers.sqlite3' | Select-Object Name, Length, LastWriteTime
```

### Step 5: เปิดบอทบน PC เดิม

- [ ] ดับเบิลคลิกไอคอน **Auto Redeem** ที่ Desktop ของ PC เดิม (หรือรัน `powershell -ExecutionPolicy Bypass -File 'D:\Project\Auto Redeem\run_monitor.ps1'`)
- [ ] รอจนขึ้น `Connected; accessible dialogs: ...`

### Step 6: ทดสอบรับข้อความจริง 1 ครั้ง

- [ ] โพสต์ลิงก์ซอง TrueMoney Gift เข้ากลุ่มที่บัญชีมองเห็น ดู log `Redeem response ...` ในหน้าต่าง และแจ้งเตือนในแชทส่วนตัวกับ bot
- [ ] ถ้าซองเป็นของตัวเอง ผล `CANNOT_GET_OWN_VOUCHER` ถือว่าผ่าน (เส้นทางทำงานครบ)

### Step 7: เปิด Autostart ฝั่ง PC เดิมกลับ

ที่ PowerShell บน PC เดิม รันครั้งเดียว:

```powershell
$project = 'D:\Project\Auto Redeem'
$startup = [Environment]::GetFolderPath('Startup')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $startup 'Auto Redeem.lnk'))
$lnk.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$lnk.Arguments = "-NoLogo -NoProfile -ExecutionPolicy Bypass -File `"$project\run_monitor.ps1`""
$lnk.WorkingDirectory = $project
$lnk.IconLocation = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe,0"
$lnk.Save()
```

### Step 8: ตรวจรอบสุดท้าย

- [ ] บอทบน PC เดิมขึ้น `Connected` และทดสอบ Step 6 ผ่าน
- [ ] โน้ตบุ๊กหยุดสนิทและไม่มี Autostart เหลือ (Step 1–2 ทำครบ)
- [ ] เปิดบอทแค่เครื่องเดียวเท่านั้น ณ เวลาใดเวลาหนึ่ง

---

## หมายเหตุสำหรับครั้งต่อไป

- ย้ายสลับเครื่องทุกครั้งใช้หลักการเดียวกัน: **หยุดต้นทางก่อน → ก๊อบ `.env` + `sessions\` + `data\` ชุดล่าสุดไปปลายทาง → เปิดปลายทาง → ถอด Autostart ต้นทาง**
- โค้ดอัปเดตผ่าน GitHub (`git pull` ที่ปลายทาง) ส่วนไฟล์สถานะ 3 อย่างด้านบนต้องก๊อบเองทุกครั้ง ไม่ได้มากับ Git
- ถ้าพลาดระหว่างทางและยังไม่ได้เปิดบอทฝั่งปลายทาง ให้หยุดทุกอย่างแล้วเปิดกลับที่ต้นทางได้เลย เพราะไฟล์ต้นทางยังไม่ถูกแตะ
