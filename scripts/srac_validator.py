#!/usr/bin/env python3
"""
SRAC2006 Input Validator (Grammar-Driven)
=========================================
Reads SRAC2006 input grammar strictly from work/01_input_grammar.yaml (Phase 1)
and validates a raw SRAC input deck or a .sh wrapper script against:
  - DTLIST / REAM0 lexical rules (col 72 limit, token length, repeat/increment,
    exact integer/real types, exact count NCI+NCR)
  - Fixed-format column widths (CASEID, 10 PDS lines, ANISN tags, CITATION sections)
  - Cross-card flag dependencies & numerical constraints (IC1..IC20, BSQ, energy
    group sums, PIJ geometry & monotonicity, INPUT2 material/nuclide bounds,
    REACT, BURNUP, PEACO, CITATION)

Dependencies: Python 3 standard library + PyYAML.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import yaml


@dataclass
class Diagnostic:
    severity: str   # "ERROR" or "WARN"
    line: int
    card: str
    message: str
    grammar_ref: str
    source_ref: str = ""

    def format(self) -> str:
        src = f" | Source: {self.source_ref}" if self.source_ref else ""
        return f"[{self.severity}] Line {self.line:4d} [{self.card}] {self.message} (Grammar: {self.grammar_ref}{src})"


def extract_input_lines(filepath: str) -> Tuple[int, List[str]]:
    """Extract SRAC input lines from either a .sh heredoc wrapper or a plain input file."""
    with open(filepath, "r", encoding="utf-8", errors="ignore") as fh:
        lines = [ln.rstrip("\r\n") for ln in fh.readlines()]

    start = None
    tag = None
    end = None
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("#"):
            continue
        m = re.search(r"cat\s+.*<<\s*['\"]?([A-Za-z0-9_]+)['\"]?", ln)
        if m:
            start = i + 1
            tag = m.group(1)
            continue
        if tag is not None and ln.strip() == tag:
            end = i
            break
    if start is not None:
        return start + 1, lines[start:end]
    return 1, lines


class GrammarIndex:
    """Indexes sections, cards, fields, lexical rules, and compile limits from 01_input_grammar.yaml."""

    def __init__(self, grammar_path: str, profile: str = "srac100m"):
        with open(grammar_path, "r", encoding="utf-8") as fh:
            self.raw: Dict[str, Any] = yaml.safe_load(fh)
        self.lexical = self.raw["lexical_rules"]
        self.limits = self.raw["compile_limits"][profile]
        self.profile = profile
        self.sections: Dict[str, Dict[str, Any]] = {}
        self.cards: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for sec in self.raw["case_loop"]["sections"]:
            sid = sec["id"]
            self.sections[sid] = sec
            for card in sec.get("cards", []):
                self.cards[(sid, card["id"])] = card

    def card_source(self, sec_id: str, card_id: str) -> str:
        c = self.cards.get((sec_id, card_id))
        if c and "source" in c:
            return c["source"]
        s = self.sections.get(sec_id, {})
        return s.get("source", "")

    def field_allowed(self, sec_id: str, card_id: str, field_name: str) -> Optional[List[Any]]:
        c = self.cards.get((sec_id, card_id), {})
        for f in c.get("fields", []):
            if f.get("name") == field_name:
                return f.get("allowed")
        return None

    def constraint_source(self, sec_id: str, card_id: str, label_substr: str) -> str:
        c = self.cards.get((sec_id, card_id), {})
        for con in c.get("constraints", []):
            if label_substr in str(con.get("error_label", "")):
                return con.get("source", self.card_source(sec_id, card_id))
        return self.card_source(sec_id, card_id)


class SRACStream:
    """Faithful Python implementation of DTLIST + REAM0 using limits from 01_input_grammar.yaml."""

    def __init__(self, start_line: int, raw_lines: List[str], gidx: GrammarIndex, diags: List[Diagnostic]):
        self.gidx = gidx
        self.diags = diags
        self.comment_char = gidx.lexical["dtlist"]["comment_col1_char"]
        self.max_col_dtlist = int(gidx.lexical["dtlist"]["max_col"])
        self.eff_max_col = int(gidx.lexical["ream0"]["effective_max_col"])
        self.max_tok_len = int(gidx.lexical["ream0"]["max_token_len"])
        self.term_char = gidx.lexical["ream0"]["line_terminator"]
        self.cont_char = gidx.lexical["ream0"]["continuation_comment"]
        self.char_width = int(gidx.lexical["ream0"]["char_word_width"])

        self.raw = [(start_line + i, ln) for i, ln in enumerate(raw_lines)]
        self.data: List[Tuple[int, str]] = []
        for ln_no, ln in self.raw:
            trimmed = ln.rstrip()
            if len(trimmed) > self.max_col_dtlist and not ln.startswith(self.comment_char):
                self.diags.append(Diagnostic(
                    "WARN", ln_no, "DTLIST",
                    f"Dòng dài {len(trimmed)} cột vượt giới hạn {self.max_col_dtlist} cột của DTLIST (phần sau cột {self.max_col_dtlist} bị cắt)",
                    "lexical_rules/dtlist", gidx.lexical["dtlist"]["source"]
                ))
            if not ln.startswith(self.comment_char):
                self.data.append((ln_no, ln))
        self.idx = 0

    def eof(self) -> bool:
        return self.idx >= len(self.data)

    def current_line_no(self) -> int:
        if self.idx < len(self.data):
            return self.data[self.idx][0]
        return self.raw[-1][0] if self.raw else 1

    def read_line(self, sec_id: str, card_id: str) -> Tuple[Optional[int], Optional[str]]:
        if self.eof():
            self.diags.append(Diagnostic(
                "ERROR", self.current_line_no(), f"{sec_id}:{card_id}",
                "Kết thúc file đột ngột (EOF) khi đang chờ đọc thẻ cố định",
                f"{sec_id}/{card_id}", self.gidx.card_source(sec_id, card_id)
            ))
            return None, None
        ln_no, ln = self.data[self.idx]
        self.idx += 1
        return ln_no, ln

    def ream(self, nca: int, nci: int, ncr: int, sec_id: str, card_id: str) -> Tuple[List[str], List[int], List[float], int]:
        """Simulate REAM0(NCA, NCI, NCR) strictly per SRAC/src/common/ream0.f."""
        av: List[str] = []
        iv: List[int] = []
        rv: List[float] = []
        first_ln = self.current_line_no()
        line = ""
        ipos = 0
        nchar = 0
        jlast = 0
        sl = -1
        gref = f"{sec_id}/{card_id}"
        sref = self.gidx.card_source(sec_id, card_id)

        if nca > 0:
            while len(av) < nca:
                if self.eof():
                    self.diags.append(Diagnostic(
                        "ERROR", first_ln, f"{sec_id}:{card_id}",
                        f"UNEXPECTED END OF INPUT DATA khi đọc {nca} từ ký tự A{self.char_width}",
                        gref, "SRAC/src/common/ream0.f:59,384"
                    ))
                    raise StopIteration("EOF")
                ln_no, raw = self.data[self.idx]
                self.idx += 1
                if first_ln == 0:
                    first_ln = ln_no
                tail = raw[self.eff_max_col:].strip()
                if tail and self.term_char not in raw[:self.eff_max_col] and not tail.startswith((self.cont_char, self.term_char)):
                    self.diags.append(Diagnostic(
                        "WARN", ln_no, f"{sec_id}:{card_id}",
                        f"Dữ liệu sau cột {self.eff_max_col} bị REAM0 bỏ qua (độ dài {len(raw.rstrip())})",
                        "lexical_rules/ream0", "SRAC/src/common/ream0.f:17,59"
                    ))
                line = raw[:self.eff_max_col].ljust(self.eff_max_col + 1)
                sl = line.find(self.term_char)
                nchar = sl if sl >= 0 else self.eff_max_col
                ipos = 0
                while ipos < nchar and len(av) < nca:
                    end = min(nchar, ipos + self.char_width)
                    av.append(line[ipos:end].ljust(self.char_width))
                    ipos = end
            if sl >= 0:
                jlast = 1

        ndata = nci + ncr
        idata = 0
        nrep = 0
        irep = 0
        cur_ln = first_ln

        while idata < ndata:
            if ipos == 0 or ipos >= nchar:
                if jlast != 0:
                    break
                if self.eof():
                    self.diags.append(Diagnostic(
                        "ERROR", cur_ln, f"{sec_id}:{card_id}",
                        f"UNEXPECTED END OF INPUT DATA (cần {ndata} số, mới đọc {idata})",
                        gref, "SRAC/src/common/ream0.f:113,384"
                    ))
                    raise StopIteration("EOF")
                cur_ln, raw = self.data[self.idx]
                self.idx += 1
                if "\t" in raw[:self.eff_max_col]:
                    self.diags.append(Diagnostic(
                        "ERROR", cur_ln, f"{sec_id}:{card_id}",
                        "Phát hiện ký tự TAB trong 72 cột đầu (REAM0 chỉ chấp nhận khoảng trắng và dấu phẩy)",
                        "lexical_rules/ream0", "SRAC/src/common/ream0.f:140"
                    ))
                tail = raw[self.eff_max_col:].strip()
                if tail and not tail.startswith((self.cont_char, self.term_char)):
                    # Only warn if there is no comment terminator before col 72
                    if self.term_char not in raw[:self.eff_max_col] and self.cont_char not in raw[:self.eff_max_col]:
                        self.diags.append(Diagnostic(
                            "WARN", cur_ln, f"{sec_id}:{card_id}",
                            f"Nội dung sau cột {self.eff_max_col} không có '/' hay '&' sẽ bị REAM0 cắt bỏ",
                            "lexical_rules/ream0", "SRAC/src/common/ream0.f:17,113"
                        ))
                line = raw[:self.eff_max_col].ljust(self.eff_max_col + 1)
                ldlr = line.find(self.cont_char)
                lslsh = line.find(self.term_char)
                if lslsh >= 0 and (ldlr < 0 or lslsh < ldlr):
                    jlast = 1
                    nchar = lslsh
                else:
                    nchar = ldlr if ldlr >= 0 else self.eff_max_col
                ipos = 0

            is_pos = -1
            i = ipos
            while i < nchar:
                ch = line[i]
                if is_pos < 0:
                    if ch != " ":
                        is_pos = i
                elif ch in " ,*()+-Ee":
                    ipos = i
                    if ch == " ":
                        j = ipos + 1
                        while j < nchar and line[j] == " ":
                            j += 1
                        ipos = j
                    if ipos < nchar and line[ipos] in "Ee":
                        if ipos + 1 < nchar and line[ipos + 1] in "+-":
                            ipos += 1
                        j = ipos + 1
                        while j < nchar and line[j] not in " ,)+-":
                            j += 1
                        ipos = j
                    break
                i += 1
            else:
                ipos = nchar

            if is_pos < 0:
                ipos = nchar
                continue

            token = line[is_pos:ipos].replace(" ", "")
            if len(token) > self.max_tok_len:
                self.diags.append(Diagnostic(
                    "ERROR", cur_ln, f"{sec_id}:{card_id}",
                    f"TOO LONG NUMERICAL DATA (>{self.max_tok_len} ký tự): '{token}'",
                    "lexical_rules/ream0", "SRAC/src/common/ream0.f:199-205"
                ))
                raise StopIteration("TOKEN_LEN")

            next_ch = line[ipos] if ipos < len(line) else " "
            if next_ch in "(*":
                try:
                    nrep = int(token)
                except ValueError:
                    self.diags.append(Diagnostic(
                        "ERROR", cur_ln, f"{sec_id}:{card_id}",
                        f"INVALID DATA AS REPEATER: '{token}'",
                        gref, "SRAC/src/common/ream0.f:226,372"
                    ))
                    raise StopIteration("BAD_REP")
                if next_ch == "*":
                    nrep = -nrep
                irep = 0
                ipos += 1
                continue

            if nrep < 0:
                try:
                    dinc = float(token)
                except ValueError:
                    self.diags.append(Diagnostic(
                        "ERROR", cur_ln, f"{sec_id}:{card_id}",
                        f"INVALID INCREMENT VALUE FOR '*': '{token}'",
                        gref, "SRAC/src/common/ream0.f:239,376"
                    ))
                    raise StopIteration("BAD_INC")
            else:
                idata += 1
                if idata <= nci:
                    try:
                        iv.append(int(token))
                    except ValueError:
                        self.diags.append(Diagnostic(
                            "ERROR", cur_ln, f"{sec_id}:{card_id}",
                            f"INVALID DATA AS INTEGER (phần tử #{idata}/{nci}): '{token}'",
                            gref, "SRAC/src/common/ream0.f:247,376"
                        ))
                        raise StopIteration("BAD_INT")
                else:
                    try:
                        rv.append(float(token))
                    except ValueError:
                        self.diags.append(Diagnostic(
                            "ERROR", cur_ln, f"{sec_id}:{card_id}",
                            f"INVALID DATA AS REAL (phần tử #{idata-nci}/{ncr}): '{token}'",
                            gref, "SRAC/src/common/ream0.f:250,380"
                        ))
                        raise StopIteration("BAD_REAL")

            if nrep > 0:
                irep += 1

            if next_ch == ")":
                if nrep <= 0:
                    self.diags.append(Diagnostic(
                        "ERROR", cur_ln, f"{sec_id}:{card_id}",
                        "INVALID RIGHT PARENTHESIS ')' không có số lặp đi kèm",
                        gref, "SRAC/src/common/ream0.f:259-262"
                    ))
                for _ in range(max(0, nrep - 1)):
                    for _k in range(irep):
                        idata += 1
                        if idata <= ndata:
                            if idata <= nci:
                                iv.append(iv[-irep])
                            else:
                                if len(rv) < irep:
                                    rv.append(float(iv[nci + len(rv) - irep]))
                                else:
                                    rv.append(rv[-irep])
                nrep = 0
                ipos += 1
                continue
            elif nrep < 0:
                if idata <= 0:
                    self.diags.append(Diagnostic(
                        "ERROR", cur_ln, f"{sec_id}:{card_id}",
                        "NO PREVIOUS VALUE FOR ADDITION ('N*d' ở đầu thẻ)",
                        gref, "SRAC/src/common/ream0.f:305-309"
                    ))
                    raise StopIteration("NO_PREV")
                cnt = -nrep
                for _ in range(cnt):
                    idata += 1
                    if idata <= nci:
                        iv.append(iv[-1] + int(dinc))
                    else:
                        if len(rv) == 0:
                            rv.append(float(iv[-1]) + dinc)
                        else:
                            rv.append(rv[-1] + dinc)
                nrep = 0
                continue
            if next_ch == ",":
                ipos += 1

        if idata > ndata:
            self.diags.append(Diagnostic(
                "ERROR", cur_ln, f"{sec_id}:{card_id}",
                f"EXCESS DATA ENCOUNTERED (cần {ndata}, đọc được {idata}) -> STOP 901",
                gref, "SRAC/src/common/ream0.f:341-348"
            ))
            raise StopIteration("EXCESS")
        elif idata < ndata:
            self.diags.append(Diagnostic(
                "ERROR", cur_ln, f"{sec_id}:{card_id}",
                f"MORE DATA REQUIRED (cần {ndata}, chỉ đọc được {idata}) -> STOP 901",
                gref, "SRAC/src/common/ream0.f:349-355"
            ))
            raise StopIteration("SHORT")

        return av, iv, rv, first_ln


def check_ascending(arr: List[float], strict: bool, name: str, ln: int, diags: List[Diagnostic]):
    for i in range(1, len(arr)):
        bad = (arr[i] <= arr[i - 1]) if strict else (arr[i] < arr[i - 1])
        if bad:
            diags.append(Diagnostic(
                "ERROR", ln, f"PIJ:{name}",
                f"Mảng {name} không tăng dần tại phần tử #{i+1}: {arr[i-1]} -> {arr[i]}",
                f"PIJ/PIJ_{name}", "SRAC/src/pij/check.f:21-51"
            ))
            break


def validate_srac_file(filepath: str, grammar_path: str, profile: str = "srac100m") -> Tuple[List[Diagnostic], Dict[str, Any]]:
    start_ln, raw_lines = extract_input_lines(filepath)
    return validate_srac_lines(raw_lines, grammar_path, profile=profile, start_ln=start_ln)


def validate_srac_lines(raw_lines: List[str], grammar_path: str, profile: str = "srac100m",
                        start_ln: int = 1, *, trace=None) -> Tuple[List[Diagnostic], Dict[str, Any]]:
    gidx = GrammarIndex(grammar_path, profile=profile)
    diags: List[Diagnostic] = []
    if not raw_lines:
        diags.append(Diagnostic("ERROR", 1, "FILE", "Không tìm thấy nội dung input SRAC trong tệp", "case_loop"))
        return diags, {"cases": 0}

    st = SRACStream(start_ln, raw_lines, gidx, diags)
    limits = gidx.limits
    pds_card = gidx.cards[("INPUT1", "PDS_FILES")]
    pds_order: List[str] = pds_card["order"]

    initl = 0
    fastp_used = False
    thermp_used = False
    nef = net = nerf = nert = 0
    case_idx = 0
    resonant_xtags: Dict[str, Tuple[str, int]] = {}
    cases_meta: List[Dict[str, Any]] = []

    try:
        while not st.eof():
            ln_cid, l_cid = st.read_line("INPUT1", "CASE_ID")
            if l_cid is None:
                break
            cid = l_cid[:4]
            if cid.strip() == "":
                if not st.eof():
                    st.read_line("INPUT1", "CASE_TITLE")
                break
            case_idx += 1
            if trace is not None:
                record = {"id": cid.strip(), "materials": []}
                trace.append(record)
            ln_tit, l_tit = st.read_line("INPUT1", "CASE_TITLE")
            if l_tit is None:
                break

            _, iopt, _, ln_ic = st.ream(0, 20, 0, "INPUT1", "CONTROL_FLAGS")
            ic = [0] + list(iopt)
            # Check allowed values from grammar YAML
            for k in range(1, 21):
                allowed = gidx.field_allowed("INPUT1", "CONTROL_FLAGS", f"IC{k}")
                if allowed is not None and ic[k] not in allowed:
                    sev = "WARN" if (k == 17 and ic[k] == 0) else "ERROR"
                    diags.append(Diagnostic(
                        sev, ln_ic, "INPUT1:CONTROL_FLAGS",
                        f"IC{k}={ic[k]} nằm ngoài tập giá trị cho phép {allowed}",
                        f"INPUT1/CONTROL_FLAGS/IC{k}", gidx.card_source("INPUT1", "CONTROL_FLAGS")
                    ))

            ic2_raw, ic5_raw, ic12_raw, ic17_raw = ic[2], ic[5], ic[12], ic[17]
            if ic[2] == -1: ic[2] = 1
            if ic[2] == -2: ic[2] = 2
            if ic[12] == -1: ic[12] = 1
            if ic[12] == -2: ic[12] = 2
            if ic[17] == 0: ic[17] = 1

            # Cross-flag constraints from INPUT1 (srac/input1.f:222,421-501)
            def err_ic(msg: str, lbl: str, sev: str = "ERROR"):
                diags.append(Diagnostic(
                    sev, ln_ic, "INPUT1:CONTROL_FLAGS", f"{msg} ({lbl})",
                    "INPUT1/CONTROL_FLAGS", gidx.constraint_source("INPUT1", "CONTROL_FLAGS", lbl)
                ))

            if (ic[2] == 1 or ic[3] in (1, 2) or abs(ic5_raw) == 2 or ic[12] == 1) and ic[1] == 0:
                err_ic("Phải đặt IC1=1 khi dùng PIJ (|IC2|=1, IC3=1/2, |IC5|=2 hoặc |IC12|=1)", "1101")
            if ic5_raw == 2 and ic12_raw == -1:
                err_ic("Cấm dùng đồng thời IC5=2 (PEACO) và IC12=-1 (nguồn bề mặt PIJ)", "1130")
            if ic5_raw == 1 and ic[3] == 2:
                err_ic("Cấm dùng đồng thời IC5=1 (IRA) và IC3=2 (Tone)", "1131")
            if ic[6] == 0 and ic[7] != 0:
                err_ic("Khi IC6=0 bắt buộc IC7=0", "1102")
            if abs(ic17_raw) >= 2 and ic[2] != 1 and ic[12] != 1:
                err_ic("Hệ số khuếch tán Benoist (|IC17|>=2) yêu cầu giải bằng PIJ (IC2=1 hoặc IC12=1)", "1103")
            if ic[6] == 0 and ic[10] == 1:
                err_ic("IC10=1 (gộp nhóm) nhưng IC6=0 (bỏ qua tính thông lượng)", "1104", sev="WARN")
            if ic[2] in (1, 2, 3, 4, 5) and ic[2] == ic[12]:
                err_ic(f"Cấm dùng trùng bộ giải IC2=IC12={ic[2]} trong cùng 1 case", "2116")
            if ic[10] != 0 and ic[13] != 0:
                err_ic("Cấm bật đồng thời gộp nhóm IC10!=0 và IC13!=0", "1121")
            if ic[7] > 4:
                err_ic(f"IC7={ic[7]} vượt quá 4", "1117")
            if ic[7] != 0 and ic[2] == 0 and ic[6] == 1:
                err_ic("Khi IC2=0 và IC6=1 bắt buộc IC7=0", "1124")
            if ic[11] != 0 and initl == 0:
                err_ic("Không thể dùng IC11!=0 (tái sử dụng hình học) ở case đầu tiên", "1118")
            if ic[12] == 5 and ic[14] != 0:
                err_ic("Cấm đặt đồng thời IC12=5 và IC14!=0", "1128")
            if ic[4] not in (0, 1):
                err_ic(f"IC4={ic[4]} phải là 0 hoặc 1", "1113")
            if ic12_raw == -1 and abs(ic17_raw) > 1:
                err_ic("Cấm đặt đồng thời IC12=-1 và |IC17|>1", "1129")
            if ic[20] == 1 and ic[2] == 0 and ic[12] != 0 and ic[10] != 0:
                err_ic("Khi IC20=1, IC2=0, IC12!=0 bắt buộc IC10=0", "1132")

            _, _, bsq_v, ln_bsq = st.ream(0, 0, 1, "INPUT1", "BUCKLING")
            bsq = bsq_v[0]
            if bsq == 0.0 and (ic[9] != 0 or ic[16] != 0):
                diags.append(Diagnostic(
                    "ERROR", ln_bsq, "INPUT1:BUCKLING",
                    "BSQ=0.0 không hợp lệ khi IC9!=0 hoặc IC16!=0 (nhập 1.0E-20 cho ô vô hạn) (1126/2126)",
                    "INPUT1/BUCKLING", gidx.constraint_source("INPUT1", "BUCKLING", "1126")
                ))

            # PDS & energy groups only on first case (INITL==0)
            if initl == 0:
                fastu_used = False
                thermu_used = False
                for pname in pds_order:
                    pln, pline = st.read_line("INPUT1", "PDS_FILES")
                    if pline is None:
                        raise StopIteration("EOF")
                    if len(pline) > st.eff_max_col:
                        diags.append(Diagnostic(
                            "ERROR", pln, f"INPUT1:PDS_{pname}",
                            f"Dòng đường dẫn PDS dài {len(pline)} > {st.eff_max_col} cột",
                            "INPUT1/PDS_FILES", gidx.card_source("INPUT1", "PDS_FILES")
                        ))
                    non_blank = len(pline) > 0 and pline[0] != " "
                    if non_blank:
                        toks = pline.split()
                        if len(toks) < 3:
                            diags.append(Diagnostic(
                                "WARN", pln, f"INPUT1:PDS_{pname}",
                                f"Dòng PDS '{pname}' thiếu từ khóa chế độ (Old/Scratch) hoặc lưu trữ (File/Core)",
                                "INPUT1/PDS_FILES", gidx.card_source("INPUT1", "PDS_FILES")
                            ))
                        else:
                            if toks[1][0].upper() not in ("O", "N", "S", "U"):
                                diags.append(Diagnostic(
                                    "ERROR", pln, f"INPUT1:PDS_{pname}",
                                    f"Chế độ tệp PDS không hợp lệ: '{toks[1]}' (phải bắt đầu bằng O/N/S/U)",
                                    "INPUT1/PDS_FILES", "SRAC/src/read/opnpds.f:26"
                                ))
                            if toks[2][0].upper() not in ("F", "C"):
                                diags.append(Diagnostic(
                                    "ERROR", pln, f"INPUT1:PDS_{pname}",
                                    f"Chế độ I/O PDS không hợp lệ: '{toks[2]}' (phải bắt đầu bằng F/C)",
                                    "INPUT1/PDS_FILES", "SRAC/src/read/lnpath.f:1"
                                ))
                    if pname == "FASTP" and non_blank: fastp_used = True
                    if pname == "THERMALP" and non_blank: thermp_used = True
                    if pname == "FASTU" and non_blank: fastu_used = True
                    if pname == "THERMALU" and non_blank: thermu_used = True

                if not fastp_used and not fastu_used:
                    diags.append(Diagnostic(
                        "ERROR", ln_ic, "INPUT1:PDS_FILES",
                        "Thiếu cả FASTP lẫn FASTU (1122/2122)",
                        "INPUT1/PDS_FILES", gidx.constraint_source("INPUT1", "PDS_FILES", "1122")
                    ))

                _, eg, _, ln_eg = st.ream(0, 4, 0, "INPUT1", "ENERGY_GROUP_COUNTS")
                nef, net, nerf, nert = eg
                if nef + net > limits["MAXNG"]:
                    diags.append(Diagnostic(
                        "ERROR", ln_eg, "INPUT1:ENERGY_GROUP_COUNTS",
                        f"NEF+NET={nef+net} vượt quá MAXNG={limits['MAXNG']} ({profile})",
                        "INPUT1/ENERGY_GROUP_COUNTS", "SRAC/src/inc/BMICRINC"
                    ))
                if net != 0 and not thermp_used and not thermu_used:
                    diags.append(Diagnostic(
                        "ERROR", ln_eg, "INPUT1:ENERGY_GROUP_COUNTS",
                        "NET!=0 nhưng thiếu cả THERMALP lẫn THERMALU (1127/2127)",
                        "INPUT1/PDS_FILES", gidx.constraint_source("INPUT1", "PDS_FILES", "1127")
                    ))
                if ic[10] == 0 and ic[13] == 0:
                    if nerf != 0:
                        diags.append(Diagnostic("ERROR", ln_eg, "INPUT1:ENERGY_GROUP_COUNTS", "IC10=IC13=0 bắt buộc NERF=0 (1105/2105)", "INPUT1/ENERGY_GROUP_COUNTS", "SRAC/src/srac/input1.f:437"))
                    if ic[4] != 0 and nert != 0:
                        diags.append(Diagnostic("ERROR", ln_eg, "INPUT1:ENERGY_GROUP_COUNTS", "IC10=IC13=0 và IC4=1 bắt buộc NERT=0 (1107/2107)", "INPUT1/ENERGY_GROUP_COUNTS", "SRAC/src/srac/input1.f:452"))
                else:
                    if nerf <= 0:
                        diags.append(Diagnostic("ERROR", ln_eg, "INPUT1:ENERGY_GROUP_COUNTS", "IC10!=0 hoặc IC13!=0 bắt buộc NERF>0 (1106/2106)", "INPUT1/ENERGY_GROUP_COUNTS", "SRAC/src/srac/input1.f:400,448"))
                    if ic[4] != 0 and nert <= 0:
                        diags.append(Diagnostic("ERROR", ln_eg, "INPUT1:ENERGY_GROUP_COUNTS", "IC10/IC13!=0 và IC4=1 bắt buộc NERT>0 (1108/2108)", "INPUT1/ENERGY_GROUP_COUNTS", "SRAC/src/srac/input1.f:406,454"))

                negf = [1] * nef
                negt = [1] * net
                ln_negf = ln_eg
                if fastp_used:
                    _, negf, _, ln_negf = st.ream(0, nef, 0, "INPUT1", "FAST_GROUP_STRUCTURE")
                if thermp_used and net != 0:
                    _, negt, _, ln_negt = st.ream(0, net, 0, "INPUT1", "THERMAL_GROUP_STRUCTURE")
                    if ic[4] == 1 and fastp_used and (sum(negf) + sum(negt) != limits["MAXNG"]):
                        diags.append(Diagnostic(
                            "ERROR", ln_negt, "INPUT1:THERMAL_GROUP_STRUCTURE",
                            f"Tổng NEGF({sum(negf)}) + NEGT({sum(negt)}) = {sum(negf)+sum(negt)} != {limits['MAXNG']} (1109/2109)",
                            "INPUT1/FAST_GROUP_STRUCTURE", "SRAC/src/srac/input1.f:469-480"
                        ))
                if ic[10] != 0 or ic[13] != 0:
                    _, necf, _, ln_necf = st.ream(0, nerf, 0, "INPUT1", "CONDENSED_FAST_STRUCTURE")
                    if sum(necf) != nef:
                        diags.append(Diagnostic(
                            "ERROR", ln_necf, "INPUT1:CONDENSED_FAST_STRUCTURE",
                            f"Tổng NECF={sum(necf)} != NEF={nef} (1110/2110)",
                            "INPUT1/CONDENSED_FAST_STRUCTURE", "SRAC/src/srac/input1.f:483-487"
                        ))
                    if ic[4] != 0:
                        _, nect, _, ln_nect = st.ream(0, nert, 0, "INPUT1", "CONDENSED_THERMAL_STRUCTURE")
                        if sum(nect) != net:
                            diags.append(Diagnostic(
                                "ERROR", ln_nect, "INPUT1:CONDENSED_THERMAL_STRUCTURE",
                                f"Tổng NECT={sum(nect)} != NET={net} (1111/2111)",
                                "INPUT1/CONDENSED_THERMAL_STRUCTURE", "SRAC/src/srac/input1.f:491-495"
                            ))

            pij_mar: List[int] = []
            pij_ln_mar = 0
            pij_nrr = 0
            cit_mat_refs: List[int] = []
            cit_ln_mat = 0
            used_modules: List[str] = []

            if ic[11] == 0:
                if initl == 0:
                    initl = 1
                    if fastp_used:
                        while True:
                            av, _, _, _ = st.ream(2, 0, 0, "USERFL", "USERFL_NUCLIDE_LOOP")
                            if av[0] == "    ":
                                break
                            if (av[0] + av[1]).strip() == "TEMPSET":
                                st.ream(0, 0, 35, "USERFL", "USERFL_TEMPSET")

                # PIJ
                if ic[1] != 0:
                    used_modules.append("PIJ")
                    _, ia, _, ln_pij = st.ream(0, 18, 0, "PIJ", "PIJ_CONTROL")
                    igt, nz, nr, nrr, nxr, ibound, nx, ny, ntpin, napin, ncell, iedpij, ngr, nda, ndpin, idivp, ibetm, iplopt = ia
                    pij_nrr = nrr
                    igt_allowed = gidx.field_allowed("PIJ", "PIJ_CONTROL", "IGT") or list(range(1, 17))
                    if igt not in igt_allowed:
                        diags.append(Diagnostic("ERROR", ln_pij, "PIJ:PIJ_CONTROL", f"IGT={igt} ngoài phạm vi {igt_allowed} (6030/6130)", "PIJ/PIJ_CONTROL", "SRAC/src/pij/pijin.f:250,287"))
                    if nr > limits["MXMESH"]:
                        diags.append(Diagnostic("ERROR", ln_pij, "PIJ:PIJ_CONTROL", f"NR={nr} vượt MXMESH={limits['MXMESH']} của bản {profile} (6025/6125)", "PIJ/PIJ_CONTROL", "SRAC/src/pij/pijin.f:151"))
                    if abs(ibound) == 1 and abs(ncell) <= 1:
                        diags.append(Diagnostic("ERROR", ln_pij, "PIJ:PIJ_CONTROL", f"|IBOUND|=1 yêu cầu |NCELL|>1 (hiện NCELL={ncell}) (6140)", "PIJ/PIJ_CONTROL", "SRAC/src/pij/pijin.f:160-164"))

                    st.ream(0, 7, 6, "PIJ", "PIJ_ITERATION")
                    if nz != nr:
                        _, nreg, _, ln_nr = st.ream(0, nz, 0, "PIJ", "PIJ_NREG")
                        if max(nreg) != nr:
                            diags.append(Diagnostic("ERROR", ln_nr, "PIJ:PIJ_NREG", f"max(NREG)={max(nreg)} != NR={nr} (1001)", "PIJ/PIJ_NREG", "SRAC/src/pij/pij1.f:262"))
                    if nr != nrr:
                        _, irr, _, ln_ir = st.ream(0, nr, 0, "PIJ", "PIJ_IRR")
                        if max(irr) != nrr:
                            diags.append(Diagnostic("ERROR", ln_ir, "PIJ:PIJ_IRR", f"max(IRR)={max(irr)} != NRR={nrr} (1002)", "PIJ/PIJ_IRR", "SRAC/src/pij/pij1.f:270"))
                    if nrr != nxr:
                        _, ixr, _, ln_ix = st.ream(0, nrr, 0, "PIJ", "PIJ_IXR")
                        if max(ixr) != nxr:
                            diags.append(Diagnostic("ERROR", ln_ix, "PIJ:PIJ_IXR", f"max(IXR)={max(ixr)} != NXR={nxr} (1003)", "PIJ/PIJ_IXR", "SRAC/src/pij/pij1.f:278"))
                    _, pij_mar, _, pij_ln_mar = st.ream(0, nrr, 0, "PIJ", "PIJ_MAR")
                    if igt in (10, 14) and napin != 0:
                        st.ream(0, napin, 0, "PIJ", "PIJ_NPIN_RING")
                    _, _, rx, ln_rx = st.ream(0, 0, nx + 1, "PIJ", "PIJ_RX")
                    if trace is not None:
                        record.update(igt=igt, rx=(ln_rx, rx), burnup=ic[20])
                    rx_len = nx if ((4 <= igt <= 7) or igt == 12) else (nx + 1)
                    check_ascending(rx[:rx_len], strict=True, name="RX", ln=ln_rx, diags=diags)

                    ndpin1 = ndpin + 1
                    if igt == 9 and napin != 0:
                        _, _, rpp, ln_rpp = st.ream(0, 0, napin, "PIJ", "PIJ_IGT9_PINS")
                        check_ascending(rpp, strict=False, name="RPP", ln=ln_rpp, diags=diags)
                        ntpin_eff = (napin * (napin + 1)) // 2
                        st.ream(0, 0, ndpin1 * ntpin_eff, "PIJ", "PIJ_IGT9_PINS")
                    elif igt == 10:
                        if napin != 0:
                            _, _, rpp, ln_rpp = st.ream(0, 0, napin, "PIJ", "PIJ_IGT10_PINS")
                            check_ascending(rpp, strict=False, name="RPP", ln=ln_rpp, diags=diags)
                        if ntpin != 0:
                            st.ream(0, 0, ntpin, "PIJ", "PIJ_IGT10_PINS")
                            _, _, rdp, ln_rdp = st.ream(0, 0, ndpin1, "PIJ", "PIJ_IGT10_PINS")
                            check_ascending(rdp, strict=True, name="RDP", ln=ln_rdp, diags=diags)
                    elif igt in (11, 12):
                        if ny > 1:
                            _, _, ty, ln_ty = st.ream(0, 0, ny, "PIJ", "PIJ_IGT11_12_PINS")
                            check_ascending(ty, strict=False, name="TY", ln=ln_ty, diags=diags)
                        if ntpin != 0:
                            _, _, rpp, ln_rpp = st.ream(0, 0, ntpin, "PIJ", "PIJ_IGT11_12_PINS")
                            check_ascending(rpp, strict=False, name="RPP", ln=ln_rpp, diags=diags)
                            st.ream(0, 0, ntpin, "PIJ", "PIJ_IGT11_12_PINS")
                            st.ream(0, 0, ndpin1 * ntpin, "PIJ", "PIJ_IGT11_12_PINS")
                    elif igt in (13, 15, 16):
                        _, _, ty, ln_ty = st.ream(0, 0, ny + 1, "PIJ", "PIJ_IGT13_15_16_PINS")
                        check_ascending(ty, strict=False, name="TY", ln=ln_ty, diags=diags)
                        if ntpin != 0:
                            _, ixp, _, ln_ixp = st.ream(0, ntpin, 0, "PIJ", "PIJ_IGT13_15_16_PINS")
                            _, iyp, _, ln_iyp = st.ream(0, ntpin, 0, "PIJ", "PIJ_IGT13_15_16_PINS")
                            if igt in (13, 16):
                                if any(x <= 0 or x > nx + 1 for x in ixp):
                                    diags.append(Diagnostic("ERROR", ln_ixp, "PIJ:NPIN_X", f"IXP phải nằm trong 1..{nx+1}", "PIJ/PIJ_IGT13_15_16_PINS", "SRAC/src/pij/pij1.f:157,235"))
                                if any(y <= 0 or y > ny + 1 for y in iyp):
                                    diags.append(Diagnostic("ERROR", ln_iyp, "PIJ:NPIN_Y", f"IYP phải nằm trong 1..{ny+1}", "PIJ/PIJ_IGT13_15_16_PINS", "SRAC/src/pij/pij1.f:166,244"))
                            _, _, radii, first = st.ream(0, 0, ndpin1 * ntpin, "PIJ", "PIJ_IGT13_15_16_PINS")
                            if trace is not None:
                                record["rings"] = (first, st.current_line_no(), ndpin1, radii)
                    elif igt == 14 and napin != 0:
                        _, _, rpp, ln_rpp = st.ream(0, 0, napin, "PIJ", "PIJ_IGT14_PINS")
                        check_ascending(rpp, strict=False, name="RPP", ln=ln_rpp, diags=diags)
                        _, _, rdp, ln_rdp = st.ream(0, 0, ndpin1, "PIJ", "PIJ_IGT14_PINS")
                        check_ascending(rdp, strict=True, name="RDP", ln=ln_rdp, diags=diags)

                    if iplopt != 0:
                        while True:
                            _, ipl, _, _ = st.ream(0, 3, 0, "PIJ", "PIJ_PLOT")
                            if ipl[2] != 0:
                                break
                    neg_mats = set(m for m in pij_mar if m < 0)
                    if neg_mats:
                        used_modules.append("PIJ1D")
                        if len(neg_mats) > 1:
                            diags.append(Diagnostic("ERROR", pij_ln_mar, "PIJ:PIJ_DOUBLE_HET", f"Có {len(neg_mats)} vật liệu dị thể kép (tối đa 1) (800/810)", "PIJ/PIJ_DOUBLE_HET", "SRAC/src/pij/pij1d.f:65,130"))
                        _, db_i, db_r, ln_db = st.ream(0, 3, 2, "PIJ", "PIJ_DOUBLE_HET")
                        if db_r[0] >= db_r[1]:
                            diags.append(Diagnostic("ERROR", ln_db, "PIJ:PIJ_DOUBLE_HET", f"Bán kính hạt DRF={db_r[0]} >= bán kính ô vi mô DRM={db_r[1]}", "PIJ/PIJ_DOUBLE_HET", "SRAC/src/pij/pij1d.f:39"))

                # ANISN
                if ic[2] == 2 or ic[12] == 2:
                    used_modules.append("ANISN")
                    im = izm = ms = id3 = igm = mm = jt = isct = isn = ige = 0
                    for blk_i in (1, 2):
                        while True:
                            ln_t, tline = st.read_line("ANISN", f"ANISN_ARRAY_BLOCK_{blk_i}")
                            if tline is None:
                                raise StopIteration("EOF")
                            kch = tline[2:3] if len(tline) >= 3 else " "
                            if kch == "T":
                                break
                            try:
                                idno = int(tline[:2])
                            except ValueError:
                                diags.append(Diagnostic("ERROR", ln_t, "ANISN", f"Thẻ nhãn ANISN không khớp FORMAT(I2,A1): '{tline[:10]}'", f"ANISN/ANISN_ARRAY_BLOCK_{blk_i}", "SRAC/src/srac/sn1ar.f:26,244"))
                                raise StopIteration("ANISN_TAG")
                            if idno == 15:
                                _, a15, _, _ = st.ream(0, 36, 0, "ANISN", "ANISN_ARRAY_BLOCK_1")
                                isct, isn, ige, izm, im, igm, ms, id3 = a15[2], a15[3], a15[4], a15[7], a15[8], a15[10], a15[14], a15[26]
                                mm = (isn * (isn + 4)) // 4 if ige == 2 else isn + 1
                                jt = isct if isct > 0 else 1
                                if ige == 2: jt = (jt * (jt + 4)) // 4
                            elif idno == 16: st.ream(0, 0, 14, "ANISN", "ANISN_ARRAY_BLOCK_1")
                            elif idno == 4:  st.ream(0, 0, im + 1, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno in (6, 7): pass
                            elif idno == 8:  st.ream(0, im, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 9:  st.ream(0, izm, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno in (10, 11): st.ream(0, ms, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 12: st.ream(0, 0, ms, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 19: st.ream(0, izm, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 20: st.ream(0, 0, izm, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 21: st.ream(0, 0, im, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno in (22, 23): st.ream(0, id3, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 24: st.ream(0, igm, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno in (25, 26): st.ream(0, 0, igm, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 27: st.ream(0, izm, 0, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            elif idno == 34: st.ream(0, 0, jt * mm, "ANISN", "ANISN_ARRAY_BLOCK_2")
                            else:
                                diags.append(Diagnostic("ERROR", ln_t, "ANISN", f"Thẻ {idno}{kch} không hợp lệ trong SN1AR (STOP 7)", "ANISN/ANISN_ARRAY_BLOCK_2", "SRAC/src/srac/sn1ar.f:137-138"))
                                raise StopIteration("ANISN_IDNO")

                # TWOTRAN
                if ic[2] == 3 or ic[12] == 3:
                    used_modules.append("TWOTRAN")
                    _, itc, _, _ = st.ream(0, 1, 0, "TWOTRAN", "TW_ITCARD")
                    for _k in range(itc[0]):
                        st.read_line("TWOTRAN", "TW_TITLES")
                    _, iw, _, ln_tw = st.ream(0, 42, 0, "TWOTRAN", "TW_INT_PARAMS")
                    isn_tw, im, jm, ievt, istart = iw[2], iw[4], iw[5], iw[10], iw[11]
                    ms, ixm, iym, igeom_tw, iedopt, isdf, imc, jmc = iw[15], iw[26], iw[27], iw[29], iw[30], iw[31], iw[39], iw[40]
                    if abs(isn_tw) % 2 != 0:
                        diags.append(Diagnostic("ERROR", ln_tw, "TWOTRAN:TW_INT_PARAMS", f"ISN={isn_tw} phải là số chẵn", "TWOTRAN/TW_INT_PARAMS", "SRAC/src/srac/sn1tr.f:215"))
                    if igeom_tw not in (1, 2, 3):
                        diags.append(Diagnostic("ERROR", ln_tw, "TWOTRAN:TW_INT_PARAMS", f"IGEOM={igeom_tw} phải là 1, 2 hoặc 3", "TWOTRAN/TW_INT_PARAMS", "SRAC/src/srac/sn1tr.f:224-226"))
                    if imc <= 0 or jmc <= 0: imc, jmc = im, jm
                    if abs(istart) != 6:
                        st.ream(0, 0, 10, "TWOTRAN", "TW_FLOAT_PARAMS")
                    _, ihx, _, ln_ihx = st.ream(0, im, 0, "TWOTRAN", "TW_FINE_MESH_COUNTS")
                    _, ihy, _, _ = st.ream(0, jm, 0, "TWOTRAN", "TW_FINE_MESH_COUNTS")
                    it_tot, jt_tot = sum(ihx), sum(ihy)
                    if it_tot * jt_tot > 5000:
                        diags.append(Diagnostic("ERROR", ln_ihx, "TWOTRAN:TW_FINE_MESH_COUNTS", f"IT*JT={it_tot*jt_tot} vượt giới hạn 5000", "TWOTRAN/TW_FINE_MESH_COUNTS", "SRAC/src/srac/sn1tr.f:423"))
                    if abs(istart) != 6:
                        _, _, xr, ln_xr = st.ream(0, 0, im + 1, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        _, _, yr, ln_yr = st.ream(0, 0, jm + 1, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        check_ascending(xr, strict=True, name="TW_XR", ln=ln_xr, diags=diags)
                        check_ascending(yr, strict=True, name="TW_YR", ln=ln_yr, diags=diags)
                        _, dc_tw, _, ln_dc = st.ream(0, im * jm, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        if any(x == 0 for x in dc_tw):
                            diags.append(Diagnostic("ERROR", ln_dc, "TWOTRAN:LDC", "Mã vật liệu bằng 0 trong bản đồ lưới thô TWOTRAN", "TWOTRAN/TW_COARSE_MESH_AND_ZONES", "SRAC/src/srac/inpt15.f:185"))
                        if ms > 0:
                            st.ream(0, ms, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                            st.ream(0, ms, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                            st.ream(0, 0, ms, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        if ievt == 4:
                            if ixm != 0: st.ream(0, 0, imc, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                            if iym != 0: st.ream(0, 0, jmc, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        if isdf != 0:
                            st.ream(0, 0, it_tot, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                            st.ream(0, 0, jt_tot, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                    if iedopt != 0:
                        _, neds, _, _ = st.ream(0, 1, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        if iedopt in (2, 4):
                            _, mn, _, _ = st.ream(0, 1, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                            st.ream(0, mn[0], 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                        for _e in range(neds[0]):
                            st.ream(0, 2, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                            st.ream(0, im * jm, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")
                    st.ream(0, im * jm, 0, "TWOTRAN", "TW_COARSE_MESH_AND_ZONES")

                # TUD
                if ic[2] == 4 or ic[12] == 4:
                    used_modules.append("TUD")
                    _, b1, _, _ = st.ream(0, 9, 0, "TUD", "TUD_BLOCK1")
                    nrmax, ib_tud = b1[0], b1[2]
                    st.ream(0, 6, 0, "TUD", "TUD_BLOCK2")
                    st.ream(0, 0, 6, "TUD", "TUD_BLOCK3")
                    st.ream(0, nrmax, 0, "TUD", "TUD_MESH")
                    st.ream(0, nrmax, 0, "TUD", "TUD_MAT")
                    st.ream(0, nrmax, 0, "TUD", "TUD_XREG")
                    st.ream(0, 0, nrmax, "TUD", "TUD_RADII")
                    st.ream(0, 0, 1, "TUD", "TUD_BUCKLING")
                    if ib_tud == 2:
                        st.ream(0, 0, 1, "TUD", "TUD_XLAMD")

            # CITATION
            if ic[2] == 5 or ic[12] == 5 or ic[14] != 0:
                used_modules.append("CITATION")
                _, cw, _, ln_cw = st.ream(0, 3, 0, "CITATION", "CIT_WRAPPER_1")
                nm_cit, nxr_cit, id_cit = cw
                ipert = 1 if nm_cit < 0 else 0
                nm_cit = abs(nm_cit)
                if id_cit < 0:
                    st.ream(0, 2, 0, "CITATION", "CIT_WRAPPER_XI_DELAY")
                    id_cit = abs(id_cit)
                if id_cit == 3:
                    _, ixyz, _, ln_ixyz = st.ream(0, nm_cit, 0, "CITATION", "CIT_WRAPPER_IXYZ")
                    if any(x < 1 or x > 8 for x in ixyz):
                        diags.append(Diagnostic("ERROR", ln_ixyz, "CITATION:CIT_WRAPPER_IXYZ", "Giá trị IXYZ phải nằm trong 1..8 (6050)", "CITATION/CIT_WRAPPER_IXYZ", "SRAC/src/cit/cit1.f:124"))
                if ipert:
                    _, pc, _, _ = st.ream(0, 1, 0, "CITATION", "CIT_PERTURBATION")
                    for _p in range(pc[0]):
                        _, pi, pr, ln_pc = st.ream(2, 2, 1, "CITATION", "CIT_PERTURBATION")
                        if pi[0] == 0:
                            diags.append(Diagnostic("ERROR", ln_pc, "CITATION:PERT", "IOPT(I)=0 không hợp lệ", "CITATION/CIT_PERTURBATION", "SRAC/src/cit/perti1.f:22"))
                        if pi[0] == 1: st.ream(0, 6, 0, "CITATION", "CIT_PERTURBATION")
                        elif pi[0] > 1: st.ream(0, 0, 6, "CITATION", "CIT_PERTURBATION")
                        if pr[0] < 0: st.ream(0, 0, int(abs(pr[0]) + 0.5), "CITATION", "CIT_PERTURBATION")

                irn_cit = 0
                if ic[2] == 5 or ic[12] == 5:
                    nregj = nregi = nregkb = 1
                    ndim = 1
                    st.read_line("CITATION", "CIT_FIXED_DECK")
                    st.read_line("CITATION", "CIT_FIXED_DECK")
                    prev_a1 = "    "
                    last_ntyp = 0
                    found_999_blank = False
                    while not st.eof():
                        cln, cline = st.read_line("CITATION", "CIT_FIXED_DECK")
                        if cline is None:
                            break
                        a1 = cline[:4].ljust(4)
                        if prev_a1 == "999 " and cline[:72].strip() == "":
                            found_999_blank = True
                            break
                        s3 = cline[:3].strip()
                        if s3.isdigit():
                            ntyp = int(s3)
                            if ntyp != 999 and ntyp < last_ntyp:
                                diags.append(Diagnostic("ERROR", cln, "CITATION:CIT_FIXED_DECK", f"Thứ tự section CITATION giảm ({ntyp:03d} < {last_ntyp:03d})", "CITATION/CIT_FIXED_DECK", "SRAC/src/cit/iptm.f:94"))
                            if ntyp != 999:
                                last_ntyp = ntyp
                            if ntyp == 1:
                                for _ in range(4):
                                    st.read_line("CITATION", "CIT_FIXED_DECK")
                            elif ntyp == 3:
                                _, lnuac = st.read_line("CITATION", "CIT_FIXED_DECK")
                                nu5 = int(lnuac[12:15].strip() or "0")
                                ndim = 1 if nu5 <= 5 else (2 if nu5 <= 10 else 3)
                                st.read_line("CITATION", "CIT_FIXED_DECK")
                                st.read_line("CITATION", "CIT_FIXED_DECK")
                            elif ntyp == 4:
                                axes = ["J"] + (["I"] if ndim >= 2 else []) + (["KB"] if ndim >= 3 else [])
                                counts = {}
                                for ax in axes:
                                    cnt = 0
                                    while True:
                                        mln, lmesh = st.read_line("CITATION", "CIT_FIXED_DECK")
                                        if lmesh is None: raise StopIteration("EOF")
                                        done = False
                                        for k in range(6):
                                            fld = lmesh[k*12:k*12+3].strip()
                                            val = int(fld) if fld else 0
                                            if val <= 0:
                                                done = True; break
                                            cnt += 1
                                        if done: break
                                    if cnt >= limits["RGX"]:
                                        diags.append(Diagnostic("ERROR", mln, "CITATION:SEC_004", f"Số vùng trục {ax} ({cnt}) >= RGX={limits['RGX']}", "CITATION/CIT_FIXED_DECK", "SRAC/src/cit/lvmx.f:44,69,94"))
                                    counts[ax] = cnt
                                nregj, nregi, nregkb = counts.get("J", 1), counts.get("I", 1), counts.get("KB", 1)
                                irn_cit = nregj * nregi * nregkb
                            elif ntyp == 5:
                                rows_per_plane = ((nregj - 1) // 24 + 1) * nregi
                                for _ in range(rows_per_plane * nregkb):
                                    zln, zl = st.read_line("CITATION", "CIT_FIXED_DECK")
                                    if zl is None: raise StopIteration("EOF")
                            elif ntyp == 6:
                                while True:
                                    _, lov = st.read_line("CITATION", "CIT_FIXED_DECK")
                                    if lov is None: raise StopIteration("EOF")
                                    if int(lov[:4].strip() or "0") == 0:
                                        break
                                    while True:
                                        _, lbox = st.read_line("CITATION", "CIT_FIXED_DECK")
                                        if lbox is None: raise StopIteration("EOF")
                                        if any(int(lbox[b*24:b*24+4].strip() or "0") == 0 for b in range(3)):
                                            break
                            elif ntyp == 8:
                                st.read_line("CITATION", "CIT_FIXED_DECK")
                            elif ntyp == 12:
                                while True:
                                    _, ls12 = st.read_line("CITATION", "CIT_FIXED_DECK")
                                    if ls12 is None or int(ls12[:3].strip() or "0") <= 0:
                                        break
                            elif ntyp == 24:
                                st.read_line("CITATION", "CIT_FIXED_DECK")
                        prev_a1 = a1
                    if not found_999_blank:
                        diags.append(Diagnostic("ERROR", st.current_line_no(), "CITATION:CIT_FIXED_DECK", "Thiếu '999' kèm 1 dòng trống kết thúc deck CITATION (6070)", "CITATION/CIT_FIXED_DECK", "SRAC/src/cit/cit1.f:138-141,212"))

                _, cit_mat_refs, _, cit_ln_mat = st.ream(0, nm_cit, 0, "CITATION", "CIT_CITTOS_MAT")
                if (ic[2] == 5 or ic[12] == 5) and nxr_cit != 0:
                    st.ream(0, irn_cit, 0, "CITATION", "CIT_CITTOS_XREG")

            # INPUT2
            _, nm_v, _, ln_nm = st.ream(0, 1, 0, "INPUT2", "MAT_COUNT")
            nmat = abs(nm_v[0])
            if nmat <= 0 or nmat > limits["MAXMAT"]:
                diags.append(Diagnostic("ERROR", ln_nm, "INPUT2:MAT_COUNT", f"NMAT={nmat} vượt quá giới hạn 1..{limits['MAXMAT']} ({profile})", "INPUT2/MAT_COUNT", "SRAC/src/inc/MATDTINC"))
            if pij_mar:
                for idx_r, mval in enumerate(pij_mar, 1):
                    if abs(mval) < 1 or abs(mval) > nmat:
                        diags.append(Diagnostic("ERROR", pij_ln_mar, "PIJ:PIJ_MAR", f"MAR({idx_r})={mval} tham chiếu vượt NMAT={nmat}", "PIJ/PIJ_MAR", "SRAC/src/pij/pij1.f:61"))
            if cit_mat_refs:
                for idx_c, mval in enumerate(cit_mat_refs, 1):
                    if mval < 1 or mval > nmat:
                        diags.append(Diagnostic("ERROR", cit_ln_mat, "CITATION:CIT_CITTOS_MAT", f"MAT({idx_c})={mval} vượt NMAT={nmat}", "CITATION/CIT_CITTOS_MAT", "SRAC/src/cit/cittos.f:16"))

            ntiso = 0
            for m in range(1, nmat + 1):
                av, iv, rv, ln_mh = st.ream(2, 2, 3, "INPUT2", "MATERIAL_LOOP")
                mname = (av[0] + av[1])
                ncom, niso = iv[0], iv[1]
                temp, xl, dancof = rv[0], rv[1], rv[2]
                if trace is not None:
                    material = {"name": mname, "line": ln_mh, "temp": temp, "isotopes": []}
                    record["materials"].append(material)
                if not mname[0].isalpha():
                    diags.append(Diagnostic("WARN", ln_mh, "INPUT2:MAT_HEADER", f"Tên vật liệu '{mname.strip()}' không bắt đầu bằng chữ cái (Manual mục 2.9 tr. 121)", "INPUT2/MATERIAL_LOOP", "Manual 2.9 p.121"))
                if niso > 0 and temp <= 0.0:
                    diags.append(Diagnostic("ERROR", ln_mh, "INPUT2:MAT_HEADER", f"Nhiệt độ TEMP={temp} K <= 0 cho vật liệu '{mname.strip()}'", "INPUT2/MATERIAL_LOOP", "SRAC/src/srac/input2.f:86"))
                if ncom > 0:
                    st.ream(ncom, 0, 0, "INPUT2", "MATERIAL_LOOP")
                elif ncom < 0:
                    st.ream(2, 0, 0, "INPUT2", "MATERIAL_LOOP")
                has_res = False
                for _iso in range(niso):
                    ncr_iso = 1 if dancof >= 0.0 else 2
                    iav, iiv, irv, ln_iso = st.ream(2, 2, ncr_iso, "INPUT2", "MATERIAL_LOOP")
                    ntiso += 1
                    ires, ixmicr = iiv[0], iiv[1]
                    dn = irv[0]
                    if trace is not None:
                        material["isotopes"].append((ln_iso, "".join(iav), dn))
                    if ires == 2:
                        has_res = True
                    if ires not in (0, 1, 2):
                        diags.append(Diagnostic("ERROR", ln_iso, "INPUT2:NUCLIDE_CARD", f"IRES={ires} phải là 0, 1 hoặc 2", "INPUT2/MATERIAL_LOOP", "SRAC/src/srac/input2.f:121"))
                    if dn < 0.0:
                        diags.append(Diagnostic("ERROR", ln_iso, "INPUT2:NUCLIDE_CARD", f"Mật độ nguyên tử âm DN={dn}", "INPUT2/MATERIAL_LOOP", "SRAC/src/srac/input2.f:121"))
                if has_res and len(mname) >= 7:
                    xtag = mname[6]
                    if xtag in resonant_xtags and resonant_xtags[xtag][0] != mname[:4]:
                        diags.append(Diagnostic(
                            "WARN", ln_mh, "INPUT2:MAT_HEADER",
                            f"Trùng ký tự thứ 7 (x-tag='{xtag}') giữa hai vật liệu cộng hưởng '{mname.strip()}' và '{resonant_xtags[xtag][0]}' (dòng {resonant_xtags[xtag][1]}) — có thể ghi đè MICREF",
                            "INPUT2/MATERIAL_LOOP", "Manual 2.9 pp.122-123"
                        ))
                    else:
                        resonant_xtags[xtag] = (mname[:4], ln_mh)

            if ntiso > limits["MXLISO"]:
                diags.append(Diagnostic("ERROR", ln_nm, "INPUT2:NUCLIDE_CARD", f"Tổng số mục nuclide ({ntiso}) vượt MXLISO={limits['MXLISO']} ({profile}) (1020/1040)", "INPUT2/MATERIAL_LOOP", "SRAC/src/srac/input2.f:152"))

            # REACT
            if ic[18] != 0:
                used_modules.append("REACT")
                icode = ic[12] if ic[12] != 0 else ic[2]
                igmax = (nerf + (nert if ic[4] != 0 else 0)) if (ic[10] != 0 and ic[12] > 0) else (nef + (net if ic[4] != 0 else 0))
                _, ri, _, ln_rc = st.ream(0, 4, 0, "REACT", "REACT_CONTROL")
                if any(x < 0 for x in ri):
                    diags.append(Diagnostic("ERROR", ln_rc, "REACT:REACT_CONTROL", f"Cờ REACT âm không hợp lệ: {ri} (8000/6500)", "REACT/REACT_CONTROL", "SRAC/src/srac/reacin.f:123"))
                if ri[3] > 0 and icode != 5:
                    diags.append(Diagnostic("ERROR", ln_rc, "REACT:REACT_CONTROL", "IOPT4>0 (conversion ratio) chỉ hỗ trợ cho CITATION (ICODE=5)", "REACT/REACT_CONTROL", "SRAC/src/srac/reacin.f:108"))
                for _k in range(ri[0]):
                    _, r1, _, _ = st.ream(2, 2, 0, "REACT", "REACT_NONFILTERED")
                    st.ream(0, r1[1] * 3, 0, "REACT", "REACT_NONFILTERED")
                for _k in range(ri[1]):
                    _, r2, _, _ = st.ream(2, 2, 0, "REACT", "REACT_FILTERED")
                    st.ream(0, r2[1] * 3, 0, "REACT", "REACT_FILTERED")
                    st.ream(0, 0, igmax, "REACT", "REACT_FILTERED")
                for _k in range(ri[2]):
                    st.ream(0, 6, igmax, "REACT", "REACT_INTEGRATED")
                if ri[3] > 0:
                    _, nrg, _, _ = st.ream(0, 1, 0, "REACT", "REACT_CONV_RATIO")
                    for _z in range(nrg[0]): st.ream(2, 0, 0, "REACT", "REACT_CONV_RATIO")
                    for _z in range(ri[3]): st.ream(0, 2, 0, "REACT", "REACT_CONV_RATIO")

            # BURNUP
            if ic[20] != 0:
                used_modules.append("BURNUP")
                _, ibc, _, ln_ibc = st.ream(0, 20, 0, "BURNUP", "BURN_BLOCK1_IBC")
                nep = ibc[0]
                if nep < 1 or nep >= limits["MXSTEP"]:
                    diags.append(Diagnostic("ERROR", ln_ibc, "BURNUP:BURN_BLOCK1_IBC", f"IBC1 (NEP={nep}) phải nằm trong 1..{limits['MXSTEP']-1} (STOP 888)", "BURNUP/BURN_BLOCK1_IBC", "SRAC/src/burn/burnin.f:134"))
                if ibc[8] > limits["MXREPL"]:
                    diags.append(Diagnostic("ERROR", ln_ibc, "BURNUP:BURN_BLOCK1_IBC", f"IBC9={ibc[8]} vượt MXREPL={limits['MXREPL']} (STOP 777)", "BURNUP/BURN_BLOCK1_IBC", "SRAC/src/burn/burnip.f:166"))
                if nmat > limits["MXZONE"]:
                    diags.append(Diagnostic("ERROR", ln_ibc, "BURNUP:BURN_BLOCK1_IBC", f"NMAT={nmat} vượt MXZONE={limits['MXZONE']} của bản {profile} (STOP 900)", "BURNUP/BURN_BLOCK1_IBC", "SRAC/src/burn/burnip.f:201"))
                _, _, pwr_v, ln_pwr = st.ream(0, 0, nep, "BURNUP", "BURN_BLOCK2_POWER")
                _, _, per_v, ln_per = st.ream(0, 0, nep, "BURNUP", "BURN_BLOCK3_PERIOD")
                ibc2 = ibc[1]
                for step_i in range(nep):
                    if ibc2 in (1, 2):
                        if pwr_v[step_i] <= 0.0 and per_v[step_i] > 0.0:
                            diags.append(Diagnostic(
                                "ERROR", ln_per, "BURNUP:BURN_BLOCK3_PERIOD",
                                f"Bước cháy #{step_i+1} làm nguội (POWER={pwr_v[step_i]}<=0) với IBC2={ibc2} yêu cầu PERIOD âm (-ngày), nhưng đang nhập {per_v[step_i]}>0 -> STOP BURNTM",
                                "BURNUP/BURN_BLOCK3_PERIOD", "SRAC/src/burn/burntm.f:53-81"
                            ))
                        elif step_i > 0 and pwr_v[step_i] > 0.0 and pwr_v[step_i - 1] > 0.0 and per_v[step_i] <= per_v[step_i - 1]:
                            diags.append(Diagnostic(
                                "ERROR", ln_per, "BURNUP:BURN_BLOCK3_PERIOD",
                                f"Bước cháy tích lũy #{step_i+1} ({per_v[step_i]}) <= bước trước ({per_v[step_i-1]}) với IBC2={ibc2} -> STOP BURNTM",
                                "BURNUP/BURN_BLOCK3_PERIOD", "SRAC/src/burn/burntm.f:41-73"
                            ))
                if ibc[1] < 0: st.ream(1, 0, 0, "BURNUP", "BURN_BLOCK4_STDNUC")
                if abs(ibc[2]) == 2: st.ream(1, 0, 0, "BURNUP", "BURN_BLOCK5_BRANCH")
                if abs(ibc[2]) == 4: st.ream(1, 1, 0, "BURNUP", "BURN_BLOCK6_INITDEN")
                if ibc[4] == 1:
                    _, cf, _, _ = st.ream(0, 2, 0, "BURNUP", "BURN_BLOCK7_CONVRATIO")
                    for _m in range(cf[0]): st.ream(1, 1, 1, "BURNUP", "BURN_BLOCK7_CONVRATIO")
                    for _m in range(cf[1]): st.ream(1, 1, 1, "BURNUP", "BURN_BLOCK7_CONVRATIO")
                if ibc[5] == 1:
                    _, nmc, _, _ = st.ream(0, 1, 0, "BURNUP", "BURN_BLOCK8_MICLIST")
                    st.ream(nmc[0], 0, 0, "BURNUP", "BURN_BLOCK8_MICLIST")
                if ibc[9] == 1:
                    st.ream(0, nmat, 0, "BURNUP", "BURN_BLOCK9_DEPLMAT")
                if abs(ibc[2]) == 3:
                    st.ream(0, 0, 1, "BURNUP", "BURN_BLOCK10_FLUXLEVEL")
                if ibc[8] > 0:
                    for _lop in range(ibc[8]):
                        st.ream(1, 0, 0, "BURNUP", "BURN_BLOCK11_REPLACE")
                        while True:
                            _, mtr, _, _ = st.ream(0, 1, 0, "BURNUP", "BURN_BLOCK11_REPLACE")
                            if mtr[0] <= 0: break
                            st.ream(0, 0, nep + 1, "BURNUP", "BURN_BLOCK11_REPLACE")

            # FSOURC_DIST (distributed fixed source when IC2_raw == -1)
            if ic[6] != 0 and ic2_raw == -1 and pij_nrr > 0:
                used_modules.append("FSOURC_DIST")
                st.ream(0, 0, pij_nrr, "FSOURC_DIST", "FSOURC_POWER_DIST")

            # PEACO
            if ic[6] != 0 and ic[2] == 1 and abs(ic5_raw) == 2:
                used_modules.append("PEACO")
                _, ip_v, _, ln_pco = st.ream(0, 1, 0, "PEACO", "PEACO_PLOT_OPT")
                if ip_v[0] < 0:
                    diags.append(Diagnostic("WARN", ln_pco, "PEACO:PEACO_PLOT_OPT", f"IPLOT={ip_v[0]} < 0: mã nguồn KHÔNG vẽ và KHÔNG in XS (khác Manual tr.147)", "PEACO/PEACO_PLOT_OPT", "SRAC/src/srac/peaco.f:418; pcoout.f:151,482"))
                if ic5_raw == -2:
                    st.ream(0, nmat, 0, "PEACO", "PEACO_NCOR")
                if ip_v[0] == 3:
                    st.ream(0, 0, 4, "PEACO", "PEACO_PLOT_WINDOWS")
                    st.ream(0, 0, 4, "PEACO", "PEACO_PLOT_WINDOWS")

            cases_meta.append({"case": cid.strip(), "modules": used_modules, "nmat": nmat})

        if not st.eof():
            ln_rem, txt_rem = st.data[st.idx]
            diags.append(Diagnostic(
                "WARN", ln_rem, "TRAILING_DATA",
                f"Còn {len(st.data) - st.idx} dòng không chú thích chưa được đọc sau khi kết thúc job (dòng đầu: '{txt_rem[:40]}')",
                "case_loop", "SRAC/src/srac/srac.f:150"
            ))
    except StopIteration:
        pass

    return diags, {"cases": len(cases_meta), "details": cases_meta}


def main():
    ap = argparse.ArgumentParser(description="Validate SRAC2006 input deck(s) or .sh script(s) using 01_input_grammar.yaml.")
    ap.add_argument("input_files", nargs="+", help="Path(s) to SRAC input file or .sh script")
    ap.add_argument("--grammar", default=os.path.join(os.path.dirname(__file__), "01_input_grammar.yaml"),
                    help="Path to 01_input_grammar.yaml")
    ap.add_argument("--profile", choices=["srac100m", "sracMax"], default="srac100m",
                    help="SRAC compile-limit profile (default: srac100m)")
    ap.add_argument("--errors-only", action="store_true", help="Only print ERROR diagnostics")
    args = ap.parse_args()

    any_err = False
    for fp in args.input_files:
        diags, meta = validate_srac_file(fp, args.grammar, profile=args.profile)
        errs = [d for d in diags if d.severity == "ERROR"]
        warns = [d for d in diags if d.severity == "WARN"]
        if errs:
            any_err = True

        print(f"=== SRAC2006 Validator ({args.profile}) ===")
        print(f"File   : {fp}")
        print(f"Grammar: {args.grammar}")
        print(f"Cases  : {meta['cases']} -> {meta.get('details', [])}")
        print(f"Result : {len(errs)} ERROR(s), {len(warns)} WARNING(s)")
        for d in (errs if args.errors_only else diags):
            print("  " + d.format())
    sys.exit(1 if any_err else 0)


if __name__ == "__main__":
    main()
