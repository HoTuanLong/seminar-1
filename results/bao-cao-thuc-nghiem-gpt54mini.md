# Báo cáo thực nghiệm APR với gpt-5.4-mini

Ngày chạy: 24/11/2026 · Model: `gpt-5.4-mini` (snapshot `gpt-5.4-mini-2026-03-17`) · `temperature = 0`, reasoning effort mặc định (`none`)

## 1. Cấu hình thực nghiệm

| Thành phần | Giá trị |
|---|---|
| Dataset | QuixBugs: 40/40 bug (toàn bộ) · BugsInPy: 100/501 · Defects4J 3.0.1: 100/854 |
| Lấy mẫu | `random.Random(seed=42)`, cùng seed cho mọi dataset |
| Strategy | `both`: **Direct** (1 lần gọi LLM) và **Test-feedback** (tối đa 3 lần, dùng chung lần gọi đầu với Direct) |
| Fault localization | Oracle mức file (đưa cho model đúng file chứa bug, lấy từ patch của developer) |
| Sandbox | Docker, `network_mode: none`, 2 CPU / 4 GB RAM mỗi task, `cap_drop: ALL` |
| Song song | QuixBugs 6 workers · BugsInPy 7→10 workers · Defects4J 3 workers |
| Thư mục kết quả | `results/quixbugs-all-gpt54mini/`, `results/bugsinpy-100-gpt54mini/`, `results/defects4j-100-gpt54mini/` |

Ý nghĩa trạng thái: `PASSED` = patch qua toàn bộ test kích hoạt bug (plausible) · `FAILED` = áp dụng được nhưng test vẫn fail · `INVALID_PATCH` = diff không áp dụng được · `COMPILE_ERROR` = không biên dịch / lỗi cú pháp · `SKIPPED` = bug không đánh giá được (baseline không hợp lệ), không gọi LLM.

Ý nghĩa correctness (chỉ cho patch `PASSED`): `VERIFIED` = giống hệt fix của developer hoặc qua differential testing (QuixBugs) · `INCORRECT` = làm hỏng test khác mà fix của developer qua (overfitting) · `UNVERIFIED` = qua full test suite nhưng không chứng minh được là đúng.

## 2. Kết quả

| Dataset | Đánh giá được | Direct PASSED | Feedback PASSED | VERIFIED (D / F) | INCORRECT (D / F) |
|---|---|---|---|---|---|
| QuixBugs | 40 | **30 (75,0%)** | **33 (82,5%)** | 24 / 26 | 0 / 0 |
| BugsInPy | 66 | **20 (30,3%)** | **28 (42,4%)** | 0 / 0 | 1 / 3 |
| Defects4J | 92 | **13 (14,1%)** | **16 (17,4%)** | 2 / 2 | 0 / 0 |

Tỷ lệ tính trên số bug **đánh giá được** (đã loại `SKIPPED`).

Phân bố trạng thái chi tiết:

| Dataset | Strategy | PASSED | FAILED | INVALID_PATCH | COMPILE_ERROR | SKIPPED |
|---|---|---|---|---|---|---|
| QuixBugs | Direct | 30 | 9 | 0 | 1 | 0 |
| | Feedback | 33 | 6 | 0 | 1 | 0 |
| BugsInPy | Direct | 20 | 38 | 7 | 1 | 34 |
| | Feedback | 28 | 33 | 5 | 0 | 34 |
| Defects4J | Direct | 13 | 55 | 16 | 8 | 8 |
| | Feedback | 16 | 59 | 13 | 4 | 8 |

Nhận xét:

- **Test-feedback luôn tốt hơn Direct**: +3 bug (QuixBugs), +8 bug (BugsInPy), +3 bug (Defects4J). Phần lớn bug sửa được đã sửa ngay ở attempt 1; feedback chủ yếu cứu thêm các patch FAILED / INVALID_PATCH / COMPILE_ERROR.
- **Độ khó tăng rõ rệt**: QuixBugs (chương trình nhỏ, 1 file) ≫ BugsInPy > Defects4J (project Java lớn, file dài, nhiều bug đa hunk).
- **Overfitting**: 3 patch BugsInPy qua test kích hoạt nhưng làm hỏng test khác (`scrapy-7`, `thefuck-30`, `youtube-dl-6`) → tỷ lệ "plausible" đánh giá cao hơn thực tế.
- **Phần lớn patch PASSED trên BugsInPy/Defects4J là `UNVERIFIED`**: chỉ chứng minh được *không có regression*, chưa chứng minh *đúng*. Cần kiểm tra thủ công hoặc so sánh ngữ nghĩa nếu muốn báo cáo "correct patch".

## 3. Chi phí và thời gian

| Dataset | Số lần gọi LLM | Input tokens | Output tokens | Chi phí |
|---|---|---|---|---|
| QuixBugs | 58 | 64K | 10K | $0,10 |
| BugsInPy | 154 | 2,26M | 53K | $1,93 |
| Defects4J | 249 | 2,65M | 103K | $2,45 |
| **Tổng bộ kết quả chính thức** | **461** | **4,97M** | **166K** | **≈ $4,48** |

- Giá tính theo bảng giá công khai: $0,75 / 1M input, $4,50 / 1M output, chưa trừ prompt caching → con số là cận trên.
- Cộng các lần chạy thử bị loại bỏ (≈ $0,7) → **tổng toàn bộ dự án ≈ $5,2**, khớp ước tính ban đầu (~$5).
- Thời gian: QuixBugs ~2 phút; Defects4J ~2 giờ; BugsInPy ~3 giờ (không tính thời gian gián đoạn). **Gọi LLM chỉ chiếm vài giây mỗi task**; thời gian chủ yếu là dựng môi trường (clone repo, cài dependency cũ cho từng bug BugsInPy, biên dịch Java) và chạy test.

## 4. Các vấn đề gặp phải trong quá trình chạy

### 4.1. Sandbox không ghi được vào workspace (lỗi môi trường Linux)

- **Hiện tượng**: mọi bug QuixBugs đều `COMPILE_ERROR` ở cả bản buggy lẫn bản fix của developer, log báo `Permission denied: 'python_programs/__pycache__'`.
- **Nguyên nhân**: container sandbox chạy bằng `root` nhưng `cap_drop: ALL` bỏ mất quyền `CAP_DAC_OVERRIDE`, nên root không ghi được vào thư mục thuộc user trên host. Trên Docker Desktop (macOS/Windows) lỗi bị che đi, trên Docker Linux thì lộ ra. Nếu không sửa, **0 bug được đánh giá**.
- **Cách sửa**: chạy container bằng UID/GID của user host (`user: "${HOST_UID}:${HOST_GID}"`, `HOME=/tmp`). Cách này còn tránh được file thuộc root không xoá được trong `work/` và `cache/`.

### 4.2. Kết nối LLM qua gateway nội bộ

- Gateway của tổ chức yêu cầu **Basic auth** và tên model có tiền tố nhà cung cấp, trong khi code ban đầu chỉ hỗ trợ `Bearer` token.
- **Cách sửa**: thêm biến tuỳ chọn `LLM_AUTH_SCHEME` (mặc định `Bearer`). Thông tin đăng nhập chỉ nằm trong `.env` (đã gitignore), không đưa lên remote.
- Gateway chỉ truy cập được khi bật **VPN**. Một lần chạy khi VPN tắt sinh ra `API_ERROR` cho `scrapy-18`; kết quả này đã bị xoá và chạy lại sau khi bật VPN.

### 4.3. Rất nhiều `INVALID_PATCH` do định dạng diff (lỗi prompt)

- **Hiện tượng**: ở lần chạy QuixBugs đầu tiên, 27/40 bug bị `INVALID_PATCH` dù nội dung sửa thường đúng.
- **Nguyên nhân**: gpt-5.4-mini quen định dạng `apply_patch` của OpenAI: hunk header `@@` không có số dòng và dòng kết thúc `*** End Patch`. `git apply` bắt buộc header dạng `@@ -12,7 +12,8 @@`, nên từ chối toàn bộ patch. Prompt cũ chỉ yêu cầu "unified diff" mà không nêu rõ ràng buộc này.
- **Cách sửa**:
  1. Prompt: bắt buộc hunk header có số dòng, cấm `*** Begin/End Patch`.
  2. `extract_patch`: bỏ các dòng `*** Begin Patch` / `*** End Patch` (giống cách đã bỏ code fence). Patch vẫn được áp dụng bằng `git apply` chuẩn, không đoán vị trí.
- **Tác động** trên QuixBugs:

| Phiên bản | Direct PASSED | Feedback PASSED | INVALID_PATCH (D / F) |
|---|---|---|---|
| Prompt cũ | 13 | 15 | 27 / 25 |
| Chỉ sửa prompt | 21 | 31 | 14 / 5 |
| Sửa prompt + bỏ wrapper (**chính thức**) | **30** | **33** | **0 / 0** |

- Các lần chạy với prompt cũ đã bị **loại bỏ hoàn toàn**; mọi kết quả chính thức dùng cùng một prompt.

### 4.4. Lỗi parser kết quả Defects4J (lỗi trong harness)

- **Hiện tượng**: một số bug Defects4J bị `ENV_ERROR` dù test thực ra đã chạy xong.
- **Nguyên nhân**: Defects4J in dấu chấm tiến độ ra stderr và dòng kết quả `Failing tests: N` ra stdout; hai luồng bị trộn nên đôi khi kết quả nằm giữa dòng (`Running ant (run.dev.tests)..... Failing tests: 5`). Regex cũ `^Failing tests:` chỉ khớp ở đầu dòng → bỏ sót → `ENV_ERROR`. Một bug sửa đúng (`Failing tests: 0`) cũng có thể bị chấm sai thành `ENV_ERROR`.
- **Tác động**: ~1/5 số bug Defects4J ở thời điểm phát hiện (`Cli-13`, `Closure-4`, `Closure-32`, …).
- **Cách sửa**: regex không neo đầu dòng; thêm unit test; chạy lại các bug bị ảnh hưởng.

### 4.5. File nguồn dùng xuống dòng CRLF (lỗi trong harness)

- **Hiện tượng**: `Chart-9`, `Chart-15`, `Math-106`, `Mockito-7`, `Mockito-23` bị loại vì "fix của developer không áp dụng được".
- **Nguyên nhân**: các file này dùng xuống dòng Windows (`\r\n`). Python đọc file và patch ở chế độ universal newline nên chuyển thành `\n`; `git apply` so khớp chính xác nên từ chối. Patch của model cũng sẽ luôn `INVALID_PATCH` với các file này.
- **Cách sửa**: `match_line_endings` đổi các dòng hunk sang CRLF **chỉ cho file đích dùng CRLF**; so khớp vẫn chính xác (không dùng `--ignore-whitespace`). Đã chạy lại 5 bug: tất cả đều đánh giá được, `Math-106` được sửa thành công ở chế độ feedback.
- Đã quét toàn bộ 100 bug BugsInPy: không có file CRLF.

### 4.6. Bug không đánh giá được (`SKIPPED`)

Đây là giới hạn của benchmark/môi trường, **không phải lỗi của model**; các bug này không gọi LLM và không tốn chi phí.

| Dataset | Số bug | Lý do |
|---|---|---|
| BugsInPy | 27 | Fix của developer vẫn fail test (dependency pin sai hoặc thiếu; ví dụ `luigi` thiếu `sanic` cho plugin `pytest-sanic`, `ansible-18` thiếu thư mục `docs`) |
| | 5 | File nguồn > 300.000 ký tự (quá dài để đưa vào prompt) |
| | 2 | Fix của developer lỗi cài đặt / biên dịch |
| Defects4J | 6 | `JacksonDatabind`: test cần phân giải DNS (`google.com`), sandbox chặn mạng (`network_mode: none`) |
| | 1 | `Lang-30`: test ký tự Unicode supplementary fail cả với fix của developer (khác biệt JDK/encoding) |
| | 1 | `Closure-169`: không tìm thấy file nguồn bị sửa |

BugsInPy có **34% bug không đánh giá được**, là vấn đề tái lập (reproducibility) đã biết của dataset này.

### 4.7. Tốc độ chạy chậm

- **Nguyên nhân**: mỗi bug BugsInPy cần virtualenv riêng với dependency cũ; nhiều gói (numpy, h5py…) phải biên dịch từ mã nguồn. Bug pandas mất 30–60 phút chỉ để dựng môi trường.
- **Cách khắc phục**: tăng workers (2 → 10), dùng chung pip wheel cache giữa các bug (`cache/pip`), giữ môi trường đã dựng (`--keep-cache`) để các lần chạy sau (model khác, prompt khác) bỏ qua bước này.

### 4.8. Gián đoạn khi chạy

- Phiên làm việc bị ngắt khi BugsInPy đang ở 73/100. Nhờ cơ chế lưu từng task (atomic) và `--resume`, chỉ cần chạy tiếp 27 bug còn lại, không mất kết quả.
- Lưu ý vận hành: tiến trình chạy nền (`&`) bỏ qua `SIGINT`, nên muốn dừng phải dùng `SIGTERM` rồi dọn container `apr-*` còn sót.

## 5. Lưu ý khi trình bày kết quả

1. **Prompt đã được chỉnh trước lần chạy chính thức**, nhưng chỉ về **định dạng diff** (số dòng trong hunk header, không wrapper), không gợi ý cách sửa bug. Nên nêu rõ điều này trong phần phương pháp.
2. **Fault localization là oracle mức file** → kết quả là cận trên so với bài toán APR thực tế (phải tự tìm file lỗi).
3. **"PASSED" là plausible, không phải correct**; tỷ lệ VERIFIED trên BugsInPy/Defects4J rất thấp, và có patch overfitting (INCORRECT).
4. **Cỡ mẫu**: 100 bug/dataset cho BugsInPy và Defects4J, sau khi loại SKIPPED còn 66 và 92 → khoảng tin cậy rộng (khoảng ±10 điểm %).
5. **Chi phí là cận trên** (chưa trừ prompt caching; giá thực tế qua gateway có thể khác).

## 6. Trạng thái mã nguồn

- Đã đẩy lên `main`: sửa sandbox (UID/GID + pip cache), hỗ trợ `LLM_AUTH_SCHEME`, ràng buộc định dạng diff (commit `5f5170a`).
- **Chưa commit**: sửa parser Defects4J (4.4) và xử lý CRLF (4.5), cùng unit test (62 test pass). Kết quả chính thức tương ứng với `5f5170a` + hai bản sửa này.
