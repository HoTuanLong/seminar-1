# Báo cáo: đánh giá correctness của patch bằng hội đồng LLM (LLM-as-a-judge)

Ngày chạy: 04/12/2026 · Patch được chấm: các lần chạy **có reasoning** của `gpt-5.4-mini` (26/11/2026) · Giám khảo: Claude Opus 5.5, Gemini 3.1 Pro, GPT-5.5

Báo cáo này bổ sung cho [bao-cao-thuc-nghiem-gpt54mini.md](bao-cao-thuc-nghiem-gpt54mini.md) và [bao-cao-so-sanh-reasoning-gpt54mini.md](bao-cao-so-sanh-reasoning-gpt54mini.md). Hai báo cáo đó đo tỷ lệ **plausible** (patch qua test). Báo cáo này bổ sung thêm hai phần cho đề D1: ước lượng tỷ lệ **correct** (patch sửa đúng) và phân tích các patch **qua test nhưng sai**.

## Tóm tắt

- **Vấn đề:** 85 patch plausible trên BugsInPy và Defects4J chưa được xác định là đúng hay sai (`UNVERIFIED`). Vì vậy tỷ lệ correct trước đây chỉ là một khoảng rất rộng (BugsInPy Feedback: 9% – 71%).
- **Cách làm:** 3 LLM khác hãng chấm độc lập từng patch, so với fix của developer, rồi lấy kết quả theo đa số. Không chạy lại thí nghiệm và không sinh patch mới.
- **Tỷ lệ correct ước lượng** (Feedback): QuixBugs **95,0%**, BugsInPy **37,9%** (plausible là 74,2%), Defects4J **31,9%** (plausible là 49,5%).
- **Gần một nửa số patch qua test trên BugsInPy là overfitting** (24/49). Trên Defects4J là 16/45.
- **Test-feedback làm tăng plausible nhiều hơn nhiều so với correct.** BugsInPy: plausible +11 bug nhưng correct chỉ +3. Defects4J: plausible +15 nhưng correct +7. Phần lớn patch mà vòng feedback "sửa thêm được" là overfitting.
- **Các giám khảo đồng thuận ở mức khá cao:** Fleiss' kappa = 0,67, mỗi cặp giám khảo đồng ý 86–87%. Cả ba đều đúng 47/47 trên các patch đã biết đáp án.
- **Chưa có người kiểm tra lại**, nên các con số trên là ước lượng của hội đồng LLM, chưa phải nhãn cuối cùng (xem mục 6).

## 1. Thiết lập

| Thành phần | Giá trị |
|---|---|
| Patch được chấm | 85 patch `UNVERIFIED` (8 QuixBugs, 41 BugsInPy, 36 Defects4J) + 47 patch đã biết đáp án (45 `VERIFIED`, 2 `INCORRECT`) để hiệu chỉnh. Direct và Feedback dùng chung patch thì chỉ chấm một lần |
| Lần chạy | `quixbugs-all-gpt54mini-reasoning`, `bugsinpy-100-gpt54mini-reasoning`, `defects4j-100-gpt54mini-reasoning` (các lần chạy không reasoning chưa được chấm) |
| Giám khảo | `claude-opus-5-5` (reasoning `high`), `gemini-3.1-pro-preview` (reasoning `high`), `gpt-5.5` (reasoning `medium`) |
| Đầu vào của giám khảo | Đoạn code lỗi (±60 dòng quanh vùng bị sửa, có số dòng), output test fail, fix của developer, patch của model. Giám khảo **được thấy fix của developer** |
| Nhãn | `correct` (tương đương fix của developer, hoặc sửa đúng nguyên nhân gốc theo cách khác), `overfitting` (có ít nhất một đầu vào hợp lệ cho kết quả khác, **bắt buộc nêu đầu vào cụ thể**), `unsure` |
| Quy tắc quyết định | 3/3 đồng ý → nhận nhãn. 2/3 đồng ý → nhận nhãn theo đa số. Còn lại → chuyển cho người chấm (lần này không có bài nào rơi vào trường hợp này) |
| Mã nguồn | `src/judge.py` (chấm), `src/judge_report.py` (tổng hợp), `tests/test_judge.py` |

Fix của developer được lấy từ đúng commit benchmark mà `setup.sh` đã ghim: QuixBugs dùng `correct_python_programs/`; BugsInPy dùng `bug_patch.txt`, bỏ các hunk sửa file test; Defects4J dùng `<id>.src.patch` đảo chiều, vì file gốc lưu theo chiều fixed → buggy.

## 2. Độ tin cậy của giám khảo

| Giám khảo | correct | overfitting | unsure |
|---|---|---|---|
| Claude Opus 5.5 | 100 | 32 | 0 |
| Gemini 3.1 Pro | 99 | 33 | 0 |
| GPT-5.5 | 82 | **50** | 0 |

| Cặp giám khảo | Đồng ý | Cohen's kappa |
|---|---|---|
| Claude – Gemini | 87% | 0,65 |
| Claude – GPT | 86% | 0,69 |
| Gemini – GPT | 86% | 0,67 |
| **Cả ba (Fleiss' kappa)** | | **0,67** (mức "substantial") |

- **GPT-5.5 khắt khe nhất.** Có 10 bài GPT nói overfitting nhưng hai giám khảo kia nói correct (đa số chọn correct). Ngược lại, Claude và Gemini mỗi bên bị "thua phiếu" 8 lần khi nói correct mà hai giám khảo còn lại nói overfitting.
- **Hiệu chỉnh trên 47 patch đã biết đáp án:** cả ba giám khảo đều đúng 100%. Đây là bằng chứng **yếu**, vì 45/47 patch giống hệt fix của developer (dễ chấm) và chỉ có 2 patch sai đã biết.
- **Không bài nào bị cả ba trả lời khác nhau,** và không giám khảo nào trả lời `unsure`.

## 3. Tỷ lệ correct ước lượng

Tính trên số bug đánh giá được. Correct = `VERIFIED` (máy xác nhận) + patch `UNVERIFIED` được hội đồng chấm `correct`.

| Dataset | Strategy | Đánh giá được | Plausible | Correct (ước lượng) | Overfitting / plausible |
|---|---|---|---|---|---|
| QuixBugs | Direct | 40 | 35 (87,5%) | **35 (87,5%)** | 0% |
| | Feedback | 40 | 38 (95,0%) | **38 (95,0%)** | 0% |
| BugsInPy | Direct | 66 | 38 (57,6%) | **22 (33,3%)** | 42% (16/38) |
| | Feedback | 66 | 49 (74,2%) | **25 (37,9%)** | 49% (24/49) |
| Defects4J | Direct | 92 | 30 (32,6%) | **22 (23,9%)** | 27% (8/30) |
| | Feedback | 91 | 45 (49,5%) | **29 (31,9%)** | 36% (16/45) |

Cột "Overfitting / plausible" gồm cả các patch `INCORRECT` mà máy đã tự phát hiện (BugsInPy: 1 ở Direct, 2 ở Feedback).

So với khoảng chưa xác định trước đây:

| Dataset (Feedback) | Trước khi chấm | Sau khi chấm |
|---|---|---|
| QuixBugs | 75,0% – 95,0% | 95,0% |
| BugsInPy | 9,1% – 71,2% | 37,9% |
| Defects4J | 9,9% – 49,5% | 31,9% |

Phân bố quyết định trên 85 patch `UNVERIFIED`:

| Dataset | correct (3/3) | correct (2/3) | overfitting (3/3) | overfitting (2/3) |
|---|---|---|---|---|
| QuixBugs | 8 | 0 | 0 | 0 |
| BugsInPy | 13 | 6 | 11 | 11 |
| Defects4J | 15 | 5 | 11 | 5 |

## 4. Phân tích: patch qua test nhưng sai

**Test-feedback chủ yếu "sửa thêm" được bằng patch overfitting.** So sánh Feedback với Direct:

| Dataset | Plausible tăng thêm | Correct tăng thêm | Phần tăng thêm là overfitting |
|---|---|---|---|
| BugsInPy | +11 | +3 | 8/11 |
| Defects4J | +15 | +7 | 8/15 |

Cách giải thích hợp lý: khi được xem output của test fail, model có xu hướng sửa để **test cụ thể đó pass**, thay vì sửa nguyên nhân gốc. Như vậy kết luận "Feedback tốt hơn Direct" trong các báo cáo trước **đúng với plausible**, nhưng mức cải thiện về correct nhỏ hơn nhiều.

**Các patch bị cả 3 giám khảo chấm overfitting** (22 bug): `Closure-13`, `Collections-9`, `Compress-23`, `JacksonCore-16`, `JxPath-12`, `Lang-37`, `Lang-5`, `Math-100`, `Math-48`, `Mockito-36`, `Time-14`, `ansible-1`, `ansible-4`, `fastapi-9`, `pandas-107`, `pandas-114`, `pandas-151`, `pandas-65`, `pandas-72`, `pandas-97`, `tornado-10`, `youtube-dl-33`.

Ví dụ minh hoạ, kèm đầu vào cụ thể mà giám khảo đưa ra:

| Bug | Nguyên nhân gốc | Patch của model làm gì | Đầu vào cho kết quả khác |
|---|---|---|---|
| `pandas-97` (3/3) | `_union` không truyền `sort` vào `_fast_union` | Với `sort=False` luôn tạo index mới với `freq=None` | `tdi[:3].union(tdi[3:], sort=False)`: fix của developer giữ `freq='D'`, patch làm mất `freq` |
| `Math-100` (3/3) | Mảng kích thước theo mọi tham số, nhưng Jacobian chỉ có cột cho tham số không bị ràng buộc | Trả mảng đủ mọi tham số, chèn `0.0` cho tham số bị ràng buộc | 3 tham số, tham số đầu bị ràng buộc: developer trả mảng 2 phần tử, patch trả 3 phần tử `[0.0, …]` |
| `tqdm-7` (2/3) | Regex coi dấu `-` nằm giữa giá trị là bắt đầu một option mới | Thay regex bằng vòng lặp tự viết qua `sys.argv` | `tqdm --desc hello world`: developer cho `desc='hello world'`, patch cho `desc='hello'` |

Bước tiếp theo nên làm: phân loại 38 patch overfitting theo kiểu lỗi (đổi hành vi ở trường hợp khác, thêm điều kiện đặc biệt, che triệu chứng, bỏ sót trường hợp biên…). Lý do và đầu vào cụ thể của từng giám khảo đã lưu sẵn trong `results/judge/*/verdicts.jsonl`.

## 5. Chi phí và thời gian

| Giám khảo | Input tokens | Output tokens | Độ trễ trung bình mỗi patch | Tổng thời gian (4 workers) |
|---|---|---|---|---|
| Claude Opus 5.5 | 584K | 80K | 6,7 giây | ~4 phút |
| Gemini 3.1 Pro | 473K | 21K | 31,8 giây | ~24 phút (3 workers) |
| GPT-5.5 | 387K | 199K | 23,3 giây | ~14 phút |

Chưa tính chi phí bằng tiền vì chưa đối chiếu bảng giá của ba model. Tổng cộng khoảng 1,4M input tokens và 0,3M output tokens, nên ước tính chỉ vài USD.

## 6. Hạn chế, cần nói rõ khi trình bày

1. **Chưa có người kiểm tra.** Nhãn là ước lượng của hội đồng LLM. `results/judge/human_review.csv` có sẵn 20 patch được chọn ngẫu nhiên trong nhóm 3/3 đồng ý. Chỉ cần kiểm tra khoảng 10 patch là có thể báo cáo "hội đồng khớp với người ở x/10 bài".
2. **Hiệu chỉnh yếu:** 100% trên 47 patch đã biết đáp án chủ yếu đến từ các patch giống hệt fix của developer.
3. **LLM có thể cùng sai.** Đồng thuận 3/3 không đảm bảo đúng. Có những nhãn còn tranh cãi được, ví dụ `scrapy-23`: GPT và Gemini chấm overfitting (một phần vì lý do tương thích Python 2, trong khi môi trường test chạy Python 3), còn Claude chấm correct, và nhãn chung là overfitting theo đa số 2/3.
4. **Thiên vị cùng họ:** GPT-5.5 cùng họ với model sinh patch (`gpt-5.4-mini`), nhưng thực tế nó lại là giám khảo khắt khe nhất.
5. **Giám khảo được thấy fix của developer.** Ngoài thực tế không có fix tham chiếu, nên kết quả này chưa nói được LLM-as-a-judge hoạt động thế nào khi không có đáp án.
6. **Phạm vi:** chỉ mới chấm các lần chạy có reasoning. Các lần chạy không reasoning (`*-gpt54mini/`) chưa được chấm.

## 7. Hướng tiếp theo

1. **Kiểm chứng tự động các đầu vào phản ví dụ:** chạy chúng trên cả patch và fix của developer trong sandbox Docker. Nếu kết quả khác nhau thật thì đó là bằng chứng overfitting chắc chắn, không cần người. Việc này cần Docker và `setup.sh`.
2. **Phân loại các patch overfitting theo kiểu lỗi** (mục 4).
3. **Chấm các lần chạy không reasoning** để so sánh tỷ lệ correct giữa có và không có reasoning.
4. **Thêm chế độ giám khảo không được xem fix của developer,** để mô phỏng điều kiện thực tế trong công nghiệp.
5. Nếu có người: kiểm tra 10–20 patch trong `human_review.csv`.

## 8. Dữ liệu và cách chạy lại

- `results/judge/<giám khảo>/verdicts.jsonl`: nhãn, độ tự tin, nguyên nhân gốc, lý do, đầu vào phản ví dụ và câu trả lời gốc của từng giám khảo.
- `results/judge/labels.csv`: nhãn của 3 giám khảo và nhãn chung của từng patch.
- `results/judge/report.md`: báo cáo tự sinh (tiếng Anh).
- `results/judge/human_review.csv`: 20 patch để người kiểm tra.

```bash
# API keys trong .env: OPENAI_API_KEY, GOOGLE_API_KEY (hoặc GEMINI_API_KEY), ANTHROPIC_API_KEY (hoặc CLAUDE_API_KEY)
python3 src/judge.py --judge anthropic:claude-opus-5-5:high --judge gemini:gemini-3.1-pro-preview:high \
  --judge openai:gpt-5.5:medium --correctness UNVERIFIED VERIFIED INCORRECT
python3 src/judge_report.py
python3 src/judge.py --judge openai:x --dry-run     # xem prompt mà giám khảo nhận được, không gọi API
```

Chạy lại sẽ bỏ qua các patch đã chấm. Muốn chấm lại từ đầu thì xoá thư mục của giám khảo đó trong `results/judge/`.
