"""Build-only changes to the pinned UnRAR decoder. Originals stay untouched."""

from pathlib import Path
import shutil

src = Path("vendor/unrar")
dst = Path(".codec/unrar-fast")
shutil.copytree(src, dst, dirs_exist_ok=True)
notice = "/*\n" + (src / "license.txt").read_text() + "\n*/\n"


def patch(file, old, new):
    p = dst / file
    s = p.read_text()
    if s.count(old) != 1:
        raise ValueError(file + " source changed")
    p.write_text(notice + s.replace(old, new))


patch(
    "crc.cpp",
    "uint CRC32(uint StartCRC,const void *Addr,size_t Size)\n{",
    """extern "C" unsigned libdeflate_crc32(unsigned,const void *,size_t);
uint CRC32(uint StartCRC,const void *Addr,size_t Size)
{
  return ~libdeflate_crc32(~StartCRC,Addr,Size);
""",
)
patch(
    "extract.cpp",
    "std::vector<byte> Buffer(File::CopyBufferSize());",
    "std::vector<byte> Buffer(524288);",
)
patch(
    "extract.cpp",
    "Unp->Init(Arc.FileHead.WinSize,Arc.FileHead.Solid);",
    """extern uint64 fgBegin(uint64,bool);
              uint64 window=Arc.FileHead.WinSize;
              if (Arc.Format==RARFMT50)
                window=fgBegin(window,Arc.FileHead.Solid);
              Unp->Init(window,Arc.FileHead.Solid);""",
)
patch(
    "unpack.cpp",
    '#include "rar.hpp"',
    '#include "rar.hpp"\n' + Path("macos/RarHistory.inc").read_text(),
)
patch(
    "unpackinline.cpp",
    "  size_t SrcPtr=UnpPtr-Distance;",
    """  if (Distance>MaxWinSize && history.file) {
    history.restore(Window,MaxWinSize,UnpPtr,WrapDown(UnpPtr-WrPtr),Distance,Length);
    return;
  }
  size_t SrcPtr=UnpPtr-Distance;""",
)
patch(
    "unpack50.cpp",
    "      UnpackFilter Filter;",
    """      if (history.file) history.retry();
      UnpackFilter Filter;""",
)
patch(
    "unpack50.cpp",
    "  UnpIO->UnpWrite(Data,WriteSize);",
    """  history.save(Data,WriteSize);
  UnpIO->UnpWrite(Data,WriteSize);""",
)
shutil.copy2("macos/RarStored.h", dst)
patch(
    "hash.hpp",
    "    uint GetCRC32();",
    """    uint GetCRC32();
    void SetStoredCRC(uint crc) { CurCRC32=~crc; }""",
)
patch("extract.cpp", '#include "rar.hpp"', '#include "rar.hpp"\n#include "RarStored.h"')
patch(
    "extract.cpp",
    "            UnstoreFile(DataIO,Arc.FileHead.UnpSize);",
    """          {
            const auto &h=Arc.FileHead;
            int processed=0;
            if (Arc.Format==RARFMT50 && Cmd->Callback && Cmd->DllOpMode==RAR_TEST &&
                h.UnpSize>=8388608 && h.UnpSize==h.PackSize && !h.Encrypted &&
                !h.SplitAfter && !h.UseHashKey && h.FileHash.Type==HASH_CRC32 &&
                Arc.NextBlockPos>=h.PackSize) {
              FGStored block={(int)Arc.GetHandle(),Arc.NextBlockPos-h.PackSize,h.UnpSize,0};
              processed=Cmd->Callback(FG_STORED,Cmd->UserData,(LPARAM)&block,0);
              if (processed<0) ErrHandler.Exit(RARX_USERBREAK);
              if (processed>0) DataIO.UnpHash.SetStoredCRC(block.crc);
            }
            if (!processed) UnstoreFile(DataIO,Arc.FileHead.UnpSize);
          }""",
)
# These fast paths are inside the SDK's contiguous-window bounds checks.
patch(
    "unpackinline.cpp",
    "    UnpPtr+=Length;",
    """    UnpPtr+=Length;
    if (Length>=32) {
      if (Distance==1) { memset(Dest,*Src,Length); return; }
      if (Distance>=Length) { memmove(Dest,Src,Length); return; }
    }""",
)
