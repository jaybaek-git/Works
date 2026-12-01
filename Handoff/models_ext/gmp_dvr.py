"""확장 모델: GMP + DVR — 전체 대역 GMP 항에 DVR (진폭 구간 꺾은선) 항을 한 행렬로 붙여 최소제곱 한 번에.
설정 (실험 파일 set): K · M · L (GMP) · dvr_seg (DVR 구간 수, 4 카드 칸 · 기본 8) · lam
아래 DVR_M · DVR_BETA 는 9 카드 큐로 못 넘기는 값이라 이 파일에서 바꿈 (고치면 VERSION 올리기).
가짜 PA 비교 (2026-12-01, 4 회 평균): GMP+DVR 은 첫 반복이 좋고 반복하면 나빠지는 경향 → 'more' 보다 반복 1 ~ 2 번 + 최고 고르기.
"""
import numpy as np

VERSION = "c-1"
DESC = "GMP + DVR (진폭 구간 꺾은선) · 최소제곱"
DVR_M = 0               # DVR 메모리 깊이 (0 = min(M, 4))
DVR_BETA = "uniform"    # "uniform" 고르게 · "knee" 피킹 켜짐 근처 (최고값의 40 ~ 75 %) 에 촘촘히


def dvr_betas(amax, nseg, mode="uniform"):
    """β 문턱값 (0 은 빼고 — 선형 항은 GMP 가 가짐)"""
    if mode == "knee":                                   # 절반은 40 ~ 75 % 에 촘촘히 (도허티 피킹 켜짐 근처)
        lo = np.linspace(0.40, 0.75, max(2, nseg // 2))
        hi = [k / nseg for k in range(1, nseg) if not (0.40 <= k / nseg <= 0.75)]
        fr = sorted(set(np.round(np.concatenate([lo, hi]), 4)))
    else:
        fr = [k / nseg for k in range(1, nseg)]
    return [amax * f for f in fr]


def dvr_cols(u, betas, Md):
    """||x(n-m)| - β| e^{jθ(n-m)}  +  교차 ||x(n-m)| - β| e^{jθ(n)} · ||x(n)| - β| e^{jθ(n-m)}"""
    a = np.abs(u) + 1e-12
    e = u / a
    cols = []
    for m in range(Md):
        am, em = np.roll(a, m), np.roll(e, m)
        for b in betas:
            cols.append(np.abs(am - b) * em)
    for m in range(1, Md):
        am, em = np.roll(a, m), np.roll(e, m)
        for b in betas:
            cols.append(np.abs(am - b) * e)
            cols.append(np.abs(a - b) * em)
    return cols


class DVRPart:
    def __init__(self, nseg, Md, mode):
        self.nseg, self.Md, self.mode, self.amax = int(nseg), int(Md), mode, None

    def betas(self):
        return dvr_betas(self.amax, self.nseg, self.mode)

    def n(self):
        nb = len(dvr_betas(1.0, self.nseg, self.mode))
        return self.Md * nb + 2 * (self.Md - 1) * nb

    def seg(self, u, s0, n):
        if self.amax is None:
            self.amax = float(np.percentile(np.abs(u), 99.99))
        pd = self.Md + 1
        idx = np.arange(s0 - pd, s0 + n + pd) % len(u)
        return np.stack(dvr_cols(u[idx], self.betas(), self.Md), axis=1)[pd:pd + n]

    def names(self):
        nb = len(dvr_betas(1.0, self.nseg, self.mode))
        out = ["DVR ||x(n-%d)|-b%d| e^jθ(n-%d)" % (m, k, m) for m in range(self.Md) for k in range(nb)]
        for m in range(1, self.Md):
            for k in range(nb):
                out += ["DVR ||x(n-%d)|-b%d| e^jθ(n)" % (m, k), "DVR ||x(n)|-b%d| e^jθ(n-%d)" % (k, m)]
        return out


def make_combo(C, base, dvr, lam):
    """base (GMP 또는 GMP+반송파별) 항 + DVR 항을 옆으로 붙인 계수 선형 모델"""
    class Combo:
        _os_capable = False

        def __init__(self):
            self.base, self.dvr, self.lam, self.w = base, dvr, float(lam), None
            self.K, self.M, self.L = getattr(base, "K", 0), getattr(base, "M", 0), getattr(base, "L", 0)
            self.odd = False

        def pad(self):
            return max(self.base.pad(), self.dvr.Md + 1)

        def _basis_seg(self, u, s0, n):
            return np.concatenate([self.base._basis_seg(u, s0, n), self.dvr.seg(u, s0, n)], axis=1)

        def basis(self, u):
            return self._basis_seg(u, 0, len(u))

        def n_coef(self):
            return self.base.n_coef() + self.dvr.n()

        def term_names(self):
            return list(self.base.term_names()) + self.dvr.names()

        def identity(self):
            w = np.zeros(self.n_coef(), complex)
            w[:self.base.n_coef()] = self.base.identity()
            self.w = w
            return w

        def fit(self, u, d, n_fit=40000, rng=None, **kw):
            if self.dvr.amax is None:
                self.dvr.amax = float(np.percentile(np.abs(u), 99.99))
            return C.DPDModel.fit(self, u, d, n_fit, rng)

        def apply(self, x, w=None, chunk=65536):
            return C.DPDModel.apply(self, x, w, chunk)

        def _os_R(self, u):
            return 1
    return Combo()


def make_model(p, eng, C):
    K, M, L = int(p.get("K", 7)), int(p.get("M", 4)), int(p.get("L", 1))
    lam = float(p.get("lam", 1e-6))
    g = C.DPDModel(K, M, L, bool(p.get("odd_only", False)), lam)
    d = DVRPart(int(p.get("dvr_seg", 8) or 8), int(p.get("dvr_m", 0) or DVR_M or min(M, 4)), str(p.get("dvr_beta") or DVR_BETA))
    m = make_combo(C, g, d, lam)
    if getattr(eng, "log", None):
        eng.log("  확장 gmp_dvr %s: GMP K%d M%d L%d + DVR 구간 %d (%s) M%d → 계수 %d 개" % (VERSION, K, M, L, d.nseg, d.mode, d.Md, m.n_coef()))
    return m
