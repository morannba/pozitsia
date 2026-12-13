"""Open the next N pages to Google: move them from wave_queue.txt to indexable.txt.
Run ONLY after moran approves the wave size. Usage: open_wave.py N   (run from generator/)"""
import sys
n = int(sys.argv[1])
idx = [l.strip() for l in open("indexable.txt", encoding="utf-8") if l.strip()]
have = set(idx)
queue = [l.strip() for l in open("wave_queue.txt", encoding="utf-8") if l.strip() and l.strip() not in have]
wave, rest = queue[:n], queue[n:]
open("indexable.txt", "w", encoding="utf-8").write("\n".join(idx + wave) + "\n")
open("wave_queue.txt", "w", encoding="utf-8").write("\n".join(rest) + ("\n" if rest else ""))
print(f"opened {len(wave)} pages; {len(idx) + len(wave)} indexable; {len(rest)} still waiting")
print("\n".join(wave))
