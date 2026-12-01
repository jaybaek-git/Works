"""확장 모델: GMP + 반송파별 + DVR — 프로그램의 'GMP+반송파별' (HybridGMPModel: 전체 대역 GMP + 반송파 · IM3 자리마다 따로 계수)
에 DVR (진폭 구간 꺾은선) 항을 한 행렬로 붙여 최소제곱 한 번에. 반송파 2 개 신호만.
설정 (실험 파일 set): K · M · L · dvr_seg (4 카드 칸 · 기본 8) · lam. DVR_M · DVR_BETA 는 아래 상수를 고침 (gmp_dvr.py 와 같은 뜻).
gmp_dvr.py 가 같은 폴더에 있어야 함 (DVR 항을 거기서 가져옴).
"""
import os
import importlib.util

VERSION = "c-1"
DESC = "GMP + 반송파별 + DVR · 최소제곱"
DVR_M = 0
DVR_BETA = "uniform"


def _gd():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gmp_dvr.py")
    spec = importlib.util.spec_from_file_location("ext_gmp_dvr_part", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_model(p, eng, C):
    gd = _gd()
    K, M, L = int(p.get("K", 7)), int(p.get("M", 4)), int(p.get("L", 1))
    lam = float(p.get("lam", 1e-6))
    sig = eng.sig
    cars = C.find_carriers(sig.x, sig.fs)
    h = C.HybridGMPModel(K, M, cars, sig.fs, lam, L=L)
    d = gd.DVRPart(int(p.get("dvr_seg", 8) or 8), int(p.get("dvr_m", 0) or DVR_M or min(M, 4)), str(p.get("dvr_beta") or DVR_BETA))
    m = gd.make_combo(C, h, d, lam)
    if getattr(eng, "log", None):
        eng.log("  확장 hgmp_dvr %s: GMP+반송파별 K%d M%d L%d + DVR 구간 %d (%s) M%d → 계수 %d 개" % (VERSION, K, M, L, d.nseg, d.mode, d.Md, m.n_coef()))
    return m
