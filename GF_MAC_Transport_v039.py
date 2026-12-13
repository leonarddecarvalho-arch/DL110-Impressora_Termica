"""GF-MAC Label Studio 0.3.7 — experimental D110; local operator only."""
import asyncio, hashlib, logging, struct, threading, queue, sys
from pathlib import Path
from PIL import Image, ImageOps
HEADER = bytes.fromhex("1D7630000C004001")

def uuid(n): return f"0000{n:04x}-0000-1000-8000-00805f9b34fb"
TX,RX,STATUS = map(uuid,(0xff02,0xff01,0xff03))
def digest(data): return hashlib.sha256(data).hexdigest()
def validate(data):
    if len(data)!=3848 or data[:8]!=HEADER: raise ValueError("Raster incompatível: esperado 96 × 320, modo 0, 3848 bytes.")
    return data
def render(src):
    rgba=src.convert("RGBA")
    bg=Image.new("RGBA",rgba.size,"white"); bg.alpha_composite(rgba)
    img=ImageOps.contain(bg.convert("L"),(320,96),Image.Resampling.LANCZOS)
    canvas=Image.new("L",(320,96),255)
    canvas.paste(img,((320-img.width)//2,(96-img.height)//2))
    mono=canvas.point(lambda p:0 if p<128 else 255,"1")
    raster=ImageOps.invert(mono.convert("L")).rotate(90,expand=True).convert("1",dither=Image.Dither.NONE)
    return validate(HEADER+raster.tobytes())
def preview(data):
    return ImageOps.invert(Image.frombytes("1",(96,320),validate(data)[8:]).convert("L")).rotate(-90,expand=True)
def shift(data, x_mm, y_mm):
    # Positive X = right; positive Y = down in the displayed label.
    dx,dy=round(x_mm*203/25.4),round(y_mm*203/25.4)
    im=preview(data)
    if not dx and not dy: return data
    bounds=ImageOps.invert(im).getbbox()
    if bounds and (bounds[0]+dx<0 or bounds[1]+dy<0 or bounds[2]+dx>320 or bounds[3]+dy>96):
        raise ValueError("Deslocamento cortaria conteúdo; reduza o ajuste.")
    out=Image.new("L",(320,96),255); out.paste(im,(dx,dy))
    return validate(HEADER+ImageOps.invert(out).rotate(90,expand=True).convert("1",dither=Image.Dither.NONE).tobytes())
def sequence(data):
    # Candidate sequence from Fichero D11s protocol, not D110 homologation.
    return [bytes.fromhex("10ff100001"),bytes.fromhex("10ff8400"),bytes(12),
            bytes.fromhex("10fffe01"),validate(data),bytes.fromhex("1d0c"),bytes.fromhex("10fffe45")]
async def transmit(client,data,log,sleep=asyncio.sleep):
    tx=client.services.get_characteristic(TX)
    if not tx or "write-without-response" not in tx.properties: raise RuntimeError("FF02 incompatível")
    for u in (RX,STATUS):
        ch=client.services.get_characteristic(u)
        if not ch or "notify" not in ch.properties: raise RuntimeError("Notificação ausente: "+u)
    inbox=asyncio.Queue()
    def notify(sender,raw):
        raw=bytes(raw); log("RX %s %s",sender.uuid,raw.hex())
        # FF03 is asynchronous status, not the FF01 query response.
        if str(sender.uuid).lower()==RX: inbox.put_nowait(raw)
    await client.start_notify(RX,notify); await client.start_notify(STATUS,notify)
    async def write(raw, delay=.05):
        size=min(20,tx.max_write_without_response_size)
        if size<1: raise RuntimeError("MTU inválido")
        for offset in range(0,len(raw),size):
            await client.write_gatt_char(tx,raw[offset:offset+size],response=False)
            await sleep(delay)
    async def query(command,expected):
        while not inbox.empty(): inbox.get_nowait()
        log("Consulta FF02 %s; aguardando FF01",command)
        await write(bytes.fromhex(command))
        raw=await asyncio.wait_for(inbox.get(),5)
        if raw.strip(b"\0\r\n ")!=expected: raise RuntimeError("Identidade/status inesperado: "+raw.hex())
    await query("10ff20f0",b"D110")
    await query("10ff20f1",b"V1.0.4")
    # 00 is a binary ready byte; query separately.
    while not inbox.empty(): inbox.get_nowait()
    log("Consulta de prontidão FF02 10ff40; aguardando FF01")
    await write(bytes.fromhex("10ff40"))
    if await asyncio.wait_for(inbox.get(),5)!=b"\x00": raise RuntimeError("Status não pronto")
    log("Pausa raster 2 ms")
    for index,raw in enumerate(sequence(data)):
        log("Etapa %d: %d bytes SHA256 %s",index+1,len(raw),digest(raw))
        await write(raw, delay=.002 if index==4 else .05)
        await sleep(.25)
    # ACK could refer to a configuration command; never certify physical output.
    log("Sequência enviada uma vez; resultado físico desconhecido. Não repetir automaticamente.")
async def local_print(data,log,address):
    from bleak import BleakScanner,BleakClient
    device=await BleakScanner.find_device_by_address(address,timeout=15)
    if not device or "D110" not in (device.name or "").upper(): raise RuntimeError("D110 conhecida não encontrada")
    async with BleakClient(device,timeout=15) as client:
        await transmit(client,data,log)

async def discover_d110(timeout=7,scanner=None):
    """Scan only; no connection and no writes. Return (name,address) pairs."""
    if scanner is None:
        from bleak import BleakScanner
        scanner=BleakScanner
    found=await scanner.discover(timeout=timeout)
    unique={}
    for device in found:
        name=(getattr(device,"name",None) or "").strip()
        address=(getattr(device,"address",None) or "").strip()
        if name and address and "D110" in name.upper():unique[address]=(name,address)
    return sorted(unique.values(),key=lambda item:(item[0].lower(),item[1]))


def battery_display(raw):
    # Operator comparison: 00 58 matched AiYin 88%; other levels not physically verified.
    if not isinstance(raw,bytes) or not raw:return "indisponível — resposta vazia"
    if len(raw)!=2 or raw[0] not in (0,2) or raw[1]>100:return "resposta "+raw.hex(" ")+" (formato inesperado)"
    return f"{raw[1]}% (D110) — "+("bateria provável (00)" if raw[0]==0 else "alimentação externa provável (02)")

async def local_battery(address):
    # Standard Bluetooth Battery Service only; no proprietary command guessed.
    from bleak import BleakScanner,BleakClient
    device=await BleakScanner.find_device_by_address(address,timeout=15)
    if not device or "D110" not in (device.name or "").upper():raise RuntimeError("D110 não encontrada")
    async with BleakClient(device,timeout=15) as client:
        ch=client.services.get_characteristic(uuid(0x2a19))
        if not ch or "read" not in ch.properties:return await proprietary_battery(client)
        raw=bytes(await asyncio.wait_for(client.read_gatt_char(ch),5))
        result=standard_battery_display(raw)
        if result=="indisponível":return await proprietary_battery(client)
        return result

def standard_battery_display(raw):
    if not isinstance(raw,bytes) or len(raw)!=1 or raw[0]>100:return "indisponível"
    return str(raw[0])+"% (serviço padrão BLE)"


async def proprietary_battery(client):
    """Experimental read-only query observed in prior D110 diagnostic; percentage with strict framing."""
    tx=client.services.get_characteristic(TX)
    rx=client.services.get_characteristic(RX)
    if not tx or not rx or "write-without-response" not in tx.properties or "notify" not in rx.properties:return "indisponível"
    inbox=asyncio.Queue()
    def notify(sender,raw):
        if str(sender.uuid).lower()==RX:inbox.put_nowait(bytes(raw))
    await client.start_notify(RX,notify)
    try:
        await client.write_gatt_char(tx,bytes.fromhex("10ff50f1"),response=False)
        try:
            return battery_display(await asyncio.wait_for(inbox.get(),5))
        except asyncio.TimeoutError:
            return "indisponível — sem resposta"
    finally:
        await client.stop_notify(RX)

