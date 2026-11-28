# Báo cáo so sánh: gpt-5.4-mini có và không có reasoning

Ngày chạy: 24/11/2026 (không reasoning) · 26/11/2026 (reasoning `medium`) · Model: `gpt-5.4-mini` (snapshot `gpt-5.4-mini-2026-03-17`)

Báo cáo này bổ sung cho [bao-cao-thuc-nghiem-gpt54mini.md](bao-cao-thuc-nghiem-gpt54mini.md) (lần chạy không reasoning). Phần cấu hình, ý nghĩa trạng thái và các vấn đề môi trường xem ở báo cáo đó.

## Tóm tắt

- **Bật reasoning `medium` tăng tỷ lệ plausible trên cả 3 dataset**, mức tăng lớn nhất ở bug khó. Với strategy Feedback: QuixBugs 82,5% → **95,0%**, BugsInPy 42,4% → **74,2%**, Defects4J 17,4% → **49,5%** (gần ×3).
- **Direct có reasoning (1 lần gọi) tốt hơn Feedback không reasoning (tối đa 3 lần gọi)** trên cả 3 dataset.
- **Số patch VERIFIED tăng**: BugsInPy 0 → 6, Defects4J 2 → 9 (Feedback). Số patch overfitting (INCORRECT) không tăng.
- **Chi phí gấp đôi** ($4,48 → $8,94), nhưng **chi phí trên mỗi bug sửa được chỉ tăng ~16%** ($0,058 → $0,068).
- Trên BugsInPy và Defects4J, chênh lệch có ý nghĩa thống kê (McNemar, p < 0,001). Trên QuixBugs thì không, vì kết quả đã gần mức tối đa.

## 1. Thiết lập

Hai lần chạy giống nhau hoàn toàn, trừ tham số reasoning:

| Thành phần | Không reasoning | Reasoning |
|---|---|---|
| `reasoning_effort` | không gửi (mặc định của model: `none`) | `medium` |
| `temperature` | `0` | không gửi (API từ chối temperature khác mặc định khi bật reasoning) |
| Prompt, dataset, seed 42, 100 bug/dataset, strategy `both`, sandbox, fault localization | giống nhau | giống nhau |
| Harness | `5f5170a` + sửa parser Defects4J và CRLF (nay là commit `5a98162`) | `cc7fb2b` = cùng harness + tuỳ chọn `LLM_REASONING_EFFORT` |
| Workers | QuixBugs 6 · BugsInPy 7→10 · Defects4J 3 | QuixBugs 6 · BugsInPy 7→2 · Defects4J 3→1 (giảm giữa chừng để nhường máy, không ảnh hưởng kết quả) |
| Thư mục kết quả | `results/<dataset>-gpt54mini/` | `results/<dataset>-gpt54mini-reasoning/` |

Hai lần chạy chọn cùng các bug và có cùng tập bug `SKIPPED` (34 BugsInPy, 8 Defects4J), nên so sánh được theo từng bug.

## 2. Kết quả chính

Tỷ lệ plausible (patch `PASSED`), tính trên số bug đánh giá được:

| Dataset | Đánh giá được | Direct: không → có reasoning | Feedback: không → có reasoning |
|---|---|---|---|
| QuixBugs | 40 | 30 (75,0%) → **35 (87,5%)** | 33 (82,5%) → **38 (95,0%)** |
| BugsInPy | 66 | 20 (30,3%) → **38 (57,6%)** | 28 (42,4%) → **49 (74,2%)** |
| Defects4J | 92 | 13 (14,1%) → **30 (32,6%)** | 16 (17,4%) → **45 (49,5%)**¹ |

¹ Tính trên 91 bug: ở attempt 3 của `Closure-76`, gateway trả `503 Service Temporarily Unavailable` sau 5 lần retry nên bị ghi `API_ERROR` (attempt 1–2 đều `FAILED`). Tính trên 92 bug thì là 48,9%.

Correctness của các patch plausible (D = Direct, F = Feedback):

| Dataset | VERIFIED không reasoning (D / F) | VERIFIED có reasoning (D / F) | INCORRECT không reasoning (D / F) | INCORRECT có reasoning (D / F) |
|---|---|---|---|---|
| QuixBugs | 24 / 26 | **27 / 30** | 0 / 0 | 0 / 0 |
| BugsInPy | 0 / 0 | **6 / 6** | 1 / 3 | 1 / 2 |
| Defects4J | 2 / 2 | **6 / 9** | 0 / 0 | 0 / 0 |

Phân bố trạng thái chi tiết:

| Dataset | Strategy | Reasoning | PASSED | FAILED | INVALID_PATCH | COMPILE_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|
| QuixBugs | Direct | không | 30 | 9 | 0 | 1 | 0 | 0 |
| | | có | 35 | 2 | 3 | 0 | 0 | 0 |
| | Feedback | không | 33 | 6 | 0 | 1 | 0 | 0 |
| | | có | 38 | 1 | 1 | 0 | 0 | 0 |
| BugsInPy | Direct | không | 20 | 38 | 7 | 1 | 0 | 34 |
| | | có | 38 | 22 | 6 | 0 | 0 | 34 |
| | Feedback | không | 28 | 33 | 5 | 0 | 0 | 34 |
| | | có | 49 | 11 | 6 | 0 | 0 | 34 |
| Defects4J | Direct | không | 13 | 55 | 16 | 8 | 0 | 8 |
| | | có | 30 | 39 | 20 | 3 | 0 | 8 |
| | Feedback | không | 16 | 59 | 13 | 4 | 0 | 8 |
| | | có | 45 | 17 | 24 | 5 | 1 | 8 |

## 3. So sánh theo từng bug

Vì hai lần chạy dùng cùng các bug, có thể đếm bug nào chỉ một bên sửa được (plausible) và kiểm định bằng McNemar exact test:

| Dataset | Strategy | Cả hai sửa được | Chỉ có reasoning sửa được | Chỉ không reasoning sửa được | p (McNemar) |
|---|---|---|---|---|---|
| QuixBugs | Direct | 27 | 8 | 3 | 0,23 |
| | Feedback | 32 | 6 | 1 | 0,13 |
| BugsInPy | Direct | 17 | 21 | 3 | < 0,001 |
| | Feedback | 27 | 22 | 1 | < 0,001 |
| Defects4J | Direct | 10 | 20 | 3 | < 0,001 |
| | Feedback | 13 | 32 | 3 | < 0,001 |

Các bug chỉ sửa được khi **không** reasoning:

- QuixBugs: `next_permutation`, `powerset`, `wrap` (Direct); `wrap` (Feedback).
- BugsInPy: `youtube-dl-33`, `youtube-dl-4`, `youtube-dl-6` (Direct); `pandas-77` (Feedback). Patch `youtube-dl-6` của bản không reasoning thực ra là INCORRECT (overfitting).
- Defects4J: `JacksonCore-7`, `Lang-51`, `Math-91` (Direct); `Lang-51`, `Math-106`, `Math-91` (Feedback).

Số bug "mất" nhỏ so với số bug "được", và có thể một phần do biến thiên ngẫu nhiên giữa các lần chạy (xem mục 6.1).

## 4. Nhận xét

- **Reasoning giúp nhiều nhất ở bug khó.** Với Feedback, mức tăng là +12,5 điểm % (QuixBugs), +31,8 (BugsInPy), +32,1 (Defects4J). Defects4J tăng gần 3 lần.
- **Reasoning và test-feedback bổ trợ nhau.** Khi có reasoning, Feedback vẫn sửa thêm được +3 / +11 / +15 bug so với Direct, bằng hoặc nhiều hơn khi không reasoning (+3 / +8 / +3). Model reasoning tận dụng output của test fail tốt hơn và cần ít attempt hơn: trung bình 1,45 → 1,18 (QuixBugs), 2,33 → 1,71 (BugsInPy), 2,71 → 2,24 (Defects4J).
- **Một lần gọi có reasoning tốt hơn ba lần gọi không reasoning:** Direct có reasoning đạt 35 / 38 / 30 bug, so với Feedback không reasoning 33 / 28 / 16.
- **Số patch được xác nhận đúng tăng:** 6 patch BugsInPy và 9 patch Defects4J giống hệt fix của developer (trước đó 0 và 2). Tuy vậy, phần lớn patch plausible trên hai dataset này vẫn là `UNVERIFIED`.
- **Overfitting không tăng:** BugsInPy Feedback có 2 patch INCORRECT (`keras-44`, `youtube-dl-6`), so với 3 khi không reasoning. Các dataset khác không có patch INCORRECT.
- **Định dạng diff vẫn là điểm yếu, rõ hơn trên Defects4J khi có reasoning:** tỷ lệ attempt bị `INVALID_PATCH` tăng từ 40/249 (16%) lên 73/207 (35%). Chủ yếu là `git apply` từ chối vì các dòng context không khớp chính xác với file Java dài; có thêm 5 diff sai cấu trúc. Như vậy một phần bug còn lại thất bại vì định dạng patch, không phải vì logic sửa sai. Một định dạng sửa dễ áp dụng hơn (ví dụ search/replace) có thể tăng kết quả thêm, nhưng sẽ thay đổi phương pháp đánh giá.

## 5. Chi phí và thời gian

| Dataset | Số lần gọi LLM (không / có) | Input tokens | Output tokens (gồm reasoning tokens) | Chi phí |
|---|---|---|---|---|
| QuixBugs | 58 / 47 | 64K / 46K | 10K / 21K | $0,10 / $0,13 |
| BugsInPy | 154 / 113 | 2,26M / 1,58M | 53K / 411K | $1,93 / $3,04 |
| Defects4J | 249 / 207 | 2,65M / 2,07M | 103K / 938K | $2,45 / $5,78 |
| **Tổng** | **461 / 367** | **4,97M / 3,70M** | **166K / 1,37M** | **$4,48 / $8,94** |

- Giá theo bảng giá công khai ($0,75 / 1M input, $4,50 / 1M output), chưa trừ prompt caching, nên là cận trên. Reasoning tokens được tính tiền như output tokens.
- **Có reasoning thì gọi LLM ít hơn**, vì Feedback dừng ngay khi có patch qua test.
- **Output mỗi lần gọi tăng mạnh:** trung bình 180 → 437 token (QuixBugs), 343 → 3.641 (BugsInPy), 415 → 4.530 (Defects4J). Độ trễ mỗi lần gọi: 2,1 → 3,5 giây, 3,6 → 18,9 giây, 3,9 → 21,9 giây.
- **Chi phí trên mỗi bug sửa được (Feedback, cộng 3 dataset):** $4,48 / 77 bug = $0,058 → $8,94 / 132 bug = $0,068.
- **Thời gian chạy:** QuixBugs ~2 phút cho cả hai lần chạy; Defects4J ~2 giờ 10 phút (lần reasoning chủ yếu chạy với 1 worker, lần trước 3 workers); BugsInPy 35 phút so với 3 giờ 21 phút. BugsInPy nhanh hơn vì dùng lại môi trường đã dựng ở lần chạy đầu (`cache/bugsinpy`), không phải nhờ reasoning. Vì vậy thời gian chạy tổng không so sánh được; nên so độ trễ mỗi lần gọi LLM ở trên.

## 6. Lưu ý khi trình bày kết quả

1. **Mỗi cấu hình chỉ chạy một lần.** Lần không reasoning dùng `temperature = 0` nên gần như tất định. Lần reasoning không đặt được temperature nên model lấy mẫu ngẫu nhiên, kết quả có thể dao động giữa các lần chạy; các bug "mất" ở mục 3 là dấu hiệu của điều này. Mức tăng trên BugsInPy và Defects4J lớn hơn nhiều so với số bug mất nên kết luận vẫn đứng vững, nhưng nếu cần con số chính xác thì nên chạy lặp 3–5 lần và báo cáo trung bình ± độ lệch chuẩn.
2. **Chỉ thử mức `medium`.** Chưa đo `low` và `high`.
3. **Các lưu ý của báo cáo trước vẫn áp dụng:** fault localization là oracle mức file (kết quả là cận trên), "PASSED" là plausible chứ chưa chắc correct, cỡ mẫu 66 và 92 bug (khoảng tin cậy khoảng ±10 điểm %), chi phí là cận trên.
4. **Defects4J Feedback có reasoning tính trên 91 bug** do lỗi gateway ở `Closure-76` (mục 2). Nếu bug này được sửa ở attempt 3 thì kết quả tăng tối đa 1 bug.

## 7. Dữ liệu và mã nguồn

- Kết quả (đã đẩy lên `main`), mỗi thư mục có `report.md`, `summary.csv`, `attempts.jsonl`, prompt, response và patch:
  - Không reasoning: `results/quixbugs-all-gpt54mini/`, `results/bugsinpy-100-gpt54mini/`, `results/defects4j-100-gpt54mini/`
  - Có reasoning: `results/quixbugs-all-gpt54mini-reasoning/`, `results/bugsinpy-100-gpt54mini-reasoning/`, `results/defects4j-100-gpt54mini-reasoning/`
- Mã nguồn: `5a98162` (sửa parser Defects4J và CRLF, cùng unit test), `cc7fb2b` (tuỳ chọn `LLM_REASONING_EFFORT`; khi bật thì gửi `reasoning_effort` và bỏ `temperature`). 63 unit test pass.
- Chạy lại với reasoning:

```bash
LLM_REASONING_EFFORT=medium bash run.sh --dataset Defects4J --sample 100 --workers 3 --run-id defects4j-100-gpt54mini-reasoning
```
