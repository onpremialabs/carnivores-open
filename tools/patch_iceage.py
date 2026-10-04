"""Parchea IceAge.exe (el lanzador original del juego, 2000) para que el panel HUNT tenga scroll.

Uso:  python tools/patch_iceage.py [IceAge.exe]

El lanzador original lee las criaturas y armas de HUNTDAT\\_RES.TXT, pero:
  - dibuja cada lista sin limite (las criaturas que sobran se salian del panel por abajo);
  - guarda como maximo 16 criaturas (despues de la 16 la tabla pisa otras variables);
  - la seleccion de criaturas y armas es una mascara de 16 bits;
  - los precios de las criaturas solo tienen 10 casillas (las siguientes leian los precios de las armas).

El parche (todo lo demas queda intacto):
  1. Mueve la tabla de criaturas (0x405C bytes por criatura) y la de precios a una zona nueva con sitio
     para 32 criaturas.
  2. Amplia a 32 bits las mascaras de seleccion de criaturas y armas.
  3. Las listas ANIMALS y WEAPONS muestran 10 filas y se desplazan con la rueda del raton: se dibujan solo
     las filas visibles y el raton y los clics cuentan el desplazamiento.
  4. Anade las secciones .patch (codigo) y .pbss (datos).

Se guarda una copia del original como IceAge.orig.exe la primera vez. Hace falta capstone, pefile y
keystone-engine (pip install capstone pefile keystone-engine).
"""
import os
import re
import shutil
import struct
import sys

import capstone
import keystone
import pefile

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'IceAge.exe')
path = os.path.abspath(path)
orig = os.path.join(os.path.dirname(path), 'IceAge.orig.exe')
if not os.path.exists(orig):
    shutil.copy(path, orig)
data = bytearray(open(orig, 'rb').read())      # siempre se parte del original

pe = pefile.PE(data=bytes(data))
BASE = pe.OPTIONAL_HEADER.ImageBase
assert BASE == 0x400000 and pe.OPTIONAL_HEADER.FileAlignment == 0x200 and pe.OPTIONAL_HEADER.SectionAlignment == 0x1000
text = pe.sections[0]


def va2off(va):
    for s in pe.sections:
        v0 = BASE + s.VirtualAddress
        if v0 <= va < v0 + max(s.Misc_VirtualSize, s.SizeOfRawData):
            return s.PointerToRawData + va - v0
    raise ValueError(hex(va))


def put_range(va, n, new, first=None):
    """Sustituye n bytes que deben ser instrucciones completas (comprueba con el desensamblador)."""
    o = va2off(va)
    got = 0
    insts = []
    for i in capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(bytes(data[o:o + 32]), va):
        if got >= n:
            break
        got += i.size
        insts.append('%s %s' % (i.mnemonic, i.op_str))
    assert got == n, '%x: %d != %d (%s)' % (va, got, n, insts)
    if first:
        assert insts[0].startswith(first), (hex(va), insts)
    data[o:o + n] = new.ljust(n, bytes([0x90]))


def put(va, old, new):
    """Sustituye bytes comprobando antes que son los esperados."""
    o = va2off(va)
    assert bytes(data[o:o + len(old)]) == bytes(old), '%x: %s != %s' % (va, bytes(data[o:o + len(old)]).hex(), bytes(old).hex())
    data[o:o + len(new)] = new


# ---------- direcciones nuevas ----------
CAVE = 0x4CA000                    # .patch (codigo)
NEWREC = 0x4CB000                  # tabla de criaturas nueva: 32 * 0x405C bytes
OLDREC, OLDREC_END = 0x474E28, 0x4B53E8
PA = 0x54BC00                      # precios de criaturas: 32 dwords
SA, SW = 0x54BD00, 0x54BD04        # desplazamiento de las listas ANIMALS y WEAPONS
BSS_END = 0x54D000
DELTA = NEWREC - OLDREC

SKIP = set(filter(None, os.environ.get('PATCH_SKIP', '').split(',')))   # (depuracion) grupos a omitir

# ---------- 1. tabla de criaturas ----------
cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
code = bytes(data[text.PointerToRawData:text.PointerToRawData + 0x6000])
rec_sites = []
text_va = BASE + text.VirtualAddress


def sweep(code):
    """Desensamblado lineal que se resincroniza tras tablas de saltos y datos."""
    off = 0
    while off < len(code):
        got = list(cs.disasm(code[off:off + 16], text_va + off, 1))
        if not got:
            off += 1
            continue
        yield got[0]
        off += got[0].size


for i in sweep(code):
    raw = code[i.address - text_va:][:i.size]
    for m in re.finditer(r'0x([0-9a-f]{6,8})', i.op_str):
        v = int(m.group(1), 16)
        if OLDREC <= v < OLDREC_END:
            pos = raw.find(struct.pack('<I', v))
            assert pos >= 0, hex(i.address)
            rec_sites.append((i.address + pos, v))
print('referencias a la tabla de criaturas:', len(rec_sites))
for va, v in rec_sites: print('  %x %x' % (va, v))
for va, v in rec_sites:
    if 'rec' not in SKIP:
        put(va, struct.pack('<I', v), struct.pack('<I', v + DELTA))

# ---------- 2. precios de criaturas (0x474318, 10 casillas) -> PA (32 casillas) ----------
OLDPA = 0x474318
for va, v, new in (
        (0x40219A + 3, OLDPA, PA),           # mov ecx,[eax*4+0x474318]
        (0x402418 + 1, OLDPA, PA),           # mov eax,0x474318
        (0x40242E + 1, 0x474340, PA + 128),  # cmp eax,0x474340 (fin del bucle de costes)
        (0x4024EC + 3, 0x474314, PA - 4),    # cmp ebx,[eax*4+0x474314]
        (0x404039 + 1, OLDPA, PA),           # mov ebp,0x474318 (al dibujar)
        (0x404A55 + 3, OLDPA, PA),           # mov eax,[ecx*4+0x474318] (al hacer clic)
        (0x406CC3 + 1, OLDPA, PA)):          # mov ebp,0x474318 (al leer _res.txt)
    if 'price' not in SKIP:
        put(va, struct.pack('<I', v), struct.pack('<I', new))

# ---------- 3. mascaras de seleccion de 16 a 32 bits ----------
put(0x404A7D + 1, b'\xff\xff\x00\x00', b'\xff\xff\xff\xff')   # mov ecx,0xffff
put(0x404A90 + 1, b'\xff\xff\x00\x00', b'\xff\xff\xff\xff')   # and eax,0xffff
put(0x404ACC + 1, b'\xff\xff\x00\x00', b'\xff\xff\xff\xff')   # mov eax,0xffff
put(0x404AE5 + 1, b'\xff\xff\x00\x00', b'\xff\xff\xff\xff')   # and eax,0xffff
# resaltado al pasar el raton: hasta 32 criaturas / armas
put(0x402170 + 1, b'\x10\x01\x00\x00', b'\x20\x01\x00\x00')
put(0x4021E0 + 1, b'\x10\x02\x00\x00', b'\x20\x02\x00\x00')

# ---------- 4. codigo nuevo ----------
ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
ROWS = 10


def scroll_list(var, count_var, hover_base, resume_row_end):
    return None


ROUTINES = {
    'yA': """
        mov edi, dword ptr [{SA:#x}]
        shl edi, 4
        neg edi
        add edi, 0x17d
        ret""",
    'yW': """
        mov edi, dword ptr [{SW:#x}]
        shl edi, 4
        neg edi
        add edi, 0x17d
        ret""",
    # cabeza del bucle que dibuja ANIMALS: esi = indice, eax = numero de criaturas
    'headA': """
        push eax
        mov eax, esi
        sub eax, dword ptr [{SA:#x}]
        js skip
        cmp eax, {ROWS}
        jge skip
        pop eax
        dec eax
        cmp esi, eax
        jne 0x404068
        jmp 0x404048
      skip:
        pop eax
        jmp 0x4040d1""",
    # cabeza del bucle que dibuja WEAPONS
    'headW': """
        push eax
        mov eax, esi
        sub eax, dword ptr [{SW:#x}]
        js skip
        cmp eax, {ROWS}
        jge skip
        pop eax
        push esi
        call 0x4021d0
        jmp 0x40410a
      skip:
        pop eax
        mov eax, dword ptr [0x474df8]
        jmp 0x40416d""",
    # fila bajo el raton (eax = fila, ecx = x) -> valor de [0x410c54]
    'hoverA': """
        cmp eax, {ROWS}
        jge done
        mov edx, eax
        add edx, dword ptr [{SA:#x}]
        cmp edx, dword ptr [0x474cdc]
        jge done
        add edx, 0x100
        mov dword ptr [0x410c54], edx
      done:
        jmp 0x405712""",
    'hoverW': """
        cmp eax, {ROWS}
        jge done
        mov edx, eax
        add edx, dword ptr [{SW:#x}]
        cmp edx, dword ptr [0x474df8]
        jge done
        add edx, 0x200
        mov dword ptr [0x410c54], edx
      done:
        jmp 0x405736""",
    # WndProc: rueda del raton
    'wndproc': """
        cmp esi, 0x100
        je 0x401e1b
        cmp esi, 0x20a
        jne 0x401e04
        mov eax, edi
        sar eax, 16
        call {wheel:#x}
        jmp 0x401e3a""",
    # eax = movimiento de la rueda (+ arriba, - abajo)
    'wheel': """
        push ebx
        push ecx
        push edx
        cmp dword ptr [0x428be8], 1
        jne wend
        mov ebx, eax
        sub esp, 8
        push esp
        call dword ptr [0x4c8370]
        mov ecx, dword ptr [esp]
        mov edx, dword ptr [esp + 4]
        add esp, 8
        cmp edx, 0x150
        jl wend
        cmp edx, 0x240
        jg wend
        cmp ecx, 0xc8
        jl tryw
        cmp ecx, 0x190
        jg tryw
        mov eax, dword ptr [0x474cdc]
        sub eax, {ROWS}
        jle wend
        mov edx, dword ptr [{SA:#x}]
        test ebx, ebx
        jg aup
        inc edx
        jmp aclamp
      aup:
        dec edx
      aclamp:
        test edx, edx
        jge a1
        xor edx, edx
      a1:
        cmp edx, eax
        jle a2
        mov edx, eax
      a2:
        mov dword ptr [{SA:#x}], edx
        mov dword ptr [0x428bc0], 0xff
        jmp wend
      tryw:
        cmp ecx, 0x190
        jl wend
        cmp ecx, 0x250
        jg wend
        mov eax, dword ptr [0x474df8]
        sub eax, {ROWS}
        jle wend
        mov edx, dword ptr [{SW:#x}]
        test ebx, ebx
        jg wup
        inc edx
        jmp wclamp
      wup:
        dec edx
      wclamp:
        test edx, edx
        jge w1
        xor edx, edx
      w1:
        cmp edx, eax
        jle w2
        mov edx, eax
      w2:
        mov dword ptr [{SW:#x}], edx
        mov dword ptr [0x428bc0], 0xff
      wend:
        pop edx
        pop ecx
        pop ebx
        ret""",
}

order = ['yA', 'yW', 'headA', 'headW', 'hoverA', 'hoverW', 'wheel', 'wndproc']
addr = {n: CAVE for n in order}
for _ in range(4):                       # los tamanos dependen de las direcciones: iterar hasta que se estabilicen
    cur = CAVE
    blobs = {}
    for n in order:
        src = ROUTINES[n].format(SA=SA, SW=SW, ROWS=ROWS, wheel=addr['wheel'])
        enc, _n = ks.asm(src, cur)
        blobs[n] = bytes(enc)
        addr[n] = cur
        cur += (len(blobs[n]) + 15) & ~15
cave = b''.join(blobs[n].ljust((len(blobs[n]) + 15) & ~15, b'\xcc') for n in order)
assert len(cave) <= 0x380, len(cave)


# The last creature of the hunt list is the "Bonus" one: until the hunter can afford it, the original shows
# the word "Bonus" instead of its name. Show its real name (kept in the cave, after the code).
import re as _re
_res = open(os.path.join(os.path.dirname(path), 'HUNTDAT', '_RES.TXT'), 'r', errors='replace').read()
_names = _re.findall(r"name\s*=\s*'([^']*)'[^{}]*?[ 	]ai\s*=\s*(\d+)", _res)
_bonus = [n for n, ai in _names if int(ai) >= 10][-1].encode('latin-1')[:30]
NAME_VA = CAVE + 0x380
cave = cave.ljust(0x380, bytes([0xCC])) + _bonus + bytes([0])
put(0x404061, struct.pack('<BI', 0x68, 0x411294), struct.pack('<BI', 0x68, NAME_VA))   # push "Bonus" -> push name


def jmp_to(va_from, va_to, size):
    enc, _n = ks.asm('jmp %#x' % va_to, va_from)
    b = bytes(enc)
    assert len(b) == 5
    return b.ljust(size, bytes([0x90]))


def call_to(va_from, va_to):
    enc, _n = ks.asm('call %#x' % va_to, va_from)
    return bytes(enc)


# desplazamiento vertical inicial de las listas: mov edi,0x17d  ->  call yA / yW
put(0x404034, b'\xbf\x7d\x01\x00\x00', call_to(0x404034, addr['yA']))
put(0x4040F5, b'\xbf\x7d\x01\x00\x00', call_to(0x4040F5, addr['yW']))
# cabeza de los bucles de dibujo
put_range(0x404043, 5, jmp_to(0x404043, addr['headA'], 5), 'dec eax')
put_range(0x404104, 6, jmp_to(0x404104, addr['headW'], 6), 'push esi')
# fila bajo el raton
put_range(0x4056FE, 20, jmp_to(0x4056FE, addr['hoverA'], 20), 'cmp eax, dword ptr [0x474cdc]')
put_range(0x405722, 20, jmp_to(0x405722, addr['hoverW'], 20), 'cmp eax, dword ptr [0x474df8]')
# rueda del raton en la WndProc
put_range(0x401DFC, 8, jmp_to(0x401DFC, addr['wndproc'], 8), 'cmp esi, 0x100')

# ---------- 5. secciones nuevas ----------
nsec_off = pe.DOS_HEADER.e_lfanew + 6
opt_off = pe.DOS_HEADER.e_lfanew + 24
sec_table = opt_off + pe.FILE_HEADER.SizeOfOptionalHeader
nsec = pe.FILE_HEADER.NumberOfSections
assert sec_table + (nsec + 2) * 40 <= pe.OPTIONAL_HEADER.SizeOfHeaders

file_end = (len(data) + 0x1FF) & ~0x1FF
data.extend(b'\0' * (file_end - len(data)))
raw_ptr = len(data)
data.extend(cave.ljust(0x400, b'\xcc'))


def section(name, vsize, vaddr, rsize, rptr, flags):
    return struct.pack('<8sIIIIIIHHI', name, vsize, vaddr, rsize, rptr, 0, 0, 0, 0, flags)


data[sec_table + nsec * 40:sec_table + (nsec + 1) * 40] = section(b'.patch', 0x1000, CAVE - BASE, 0x400, raw_ptr, 0xE0000020)
data[sec_table + (nsec + 1) * 40:sec_table + (nsec + 2) * 40] = section(b'.pbss', BSS_END - NEWREC, NEWREC - BASE, 0, 0, 0xC0000080)
struct.pack_into('<H', data, nsec_off, nsec + 2)
struct.pack_into('<I', data, opt_off + 56, BSS_END - BASE)         # SizeOfImage
struct.pack_into('<I', data, opt_off + 64, 0)                      # CheckSum

open(path, 'wb').write(bytes(data))
print('Parcheado %s (%d rutinas, %d bytes de codigo, %d referencias a la tabla de criaturas)'
      % (path, len(order), len(cave), len(rec_sites)))
