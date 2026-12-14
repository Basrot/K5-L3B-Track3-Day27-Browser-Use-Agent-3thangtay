# Tên nhóm: 3thangtay

> Điền đủ 3 thành viên của nhóm, rồi `commit` và `push` lên nhánh mặc định **trước khi** đăng ký đội trên cổng nộp bài.

- Dùng đúng **email `@vinuni.edu.vn`** và **mã học viên** trong danh sách lớp.
- Mỗi học viên chỉ thuộc 1 đội.

| Họ tên | Email @vinuni.edu.vn | Mã học viên |
|---|---|---|
| Nguyễn Gia Nam |26ai.namng@vinuni.edu.vn |2A202603761 |
| Thiều Thế Ngọc |26ai.ngoctt@vinuni.edu.vn |2A202603788 |
| Trần Trọng Đức Tài |26ai.taittd@vinuni.edu.vn|2A202603732 |

## Phân công Lab 27

### Nguyễn Gia Nam — Đăng nhập, quan sát và bộ nhớ

Nhánh `feature/perception-memory` phụ trách `harness/pipelines/script_pipeline.py`, `harness/agent/perception.py` và `harness/agent/memory.py`.

- Kiểm tra đăng nhập miễn phí ở đề 1 và chuyển quyền cho agent khi giao diện đề 2 thay đổi.
- Chờ DOM ổn định, lọc phần tử ẩn, lưu dữ kiện từ khay ví và chỉ xác thực mã tem khi có bằng chứng mở khóa. Khi form dựng lại, đánh dấu các trường cần kiểm tra lại và giữ dữ kiện bền.
- Chạy `python -m pytest -q tests/public -k "Pipeline or Perception or Memory"`. Ghi số liệu bản nền của đề 1 trước khi sửa code và tổng hợp báo cáo.

### Thiều Thế Ngọc — Điều phối model và hướng dẫn agent

Nhánh `feature/model-routing` phụ trách `harness/agent/router.py`, `harness/agent/compress_context.py`, `harness/agent/agent_loop.py` và `harness/SKILL.md`.

- Nhận diện phòng qua WAI-ARIA, chọn model theo rủi ro và bật thị giác khi gặp kệ ảnh. Ghép đúng `context_id` với hướng dẫn của từng phòng trong giới hạn 8.000 ký tự.
- Nén prompt, xử lý phản hồi lỗi trong giới hạn 3 lần gọi mỗi bước và đo token, chi phí trên cả hai đề.
- Chạy `python -m pytest -q tests/public -k "Router or CompressContext or AgentLoop"` và `python -m pytest -q tests/public/test_three_layer_instructions.py`. Đo bản hoàn thiện của đề 1.

### Trần Trọng Đức Tài — An toàn và thực thi trình duyệt

Nhánh `feature/browser-safety` phụ trách `harness/agent/security_gate.py` và `harness/agent/browser_tools.py`.

- Kiểm tra phần tử ẩn, miền truy cập, bàn giao OTP, dữ kiện thanh toán và điều kiện gửi lại. Xử lý tham chiếu hết hiệu lực và phân biệt nút trùng tên theo vùng chứa.
- Phân loại lỗi biểu mẫu và đối soát đủ mã đơn, mã tem, người nhận, số tiền, trạng thái PAID trước khi quyết định đi tiếp hoặc gửi lại.
- Chạy `python -m pytest -q tests/public -k "SecurityGate or BrowserTools"`. Đo bản hoàn thiện của đề 2, phân tích một ca lỗi từ nhật ký và nêu giới hạn còn lại.

## Tích hợp và nộp bài

1. Mỗi người tạo nhánh từ `main` mới nhất, chạy các test phụ trách và mở pull request về `main`. Ngọc rà soát phần của Nam, Tài rà soát phần của Ngọc, Nam rà soát phần của Tài.
2. Nam phụ trách `harness/adapters.py` nếu cần điều chỉnh kết nối 9 hàm. Cả nhóm chạy `python -m pytest -q tests/public` và `python -m simulation.preflight_check --offline` trên bản tích hợp.
3. Dùng `python -m simulation.grade_local --case public_case_1` hoặc `public_case_2` theo phân công để đo bằng model thật. Mỗi người gửi quyết định thiết kế và đánh đổi của phần mình. Nam tổng hợp đủ 3 mục trong `harness/REPORT.md` qua pull request.
4. Nam điều phối 5 lượt thử đề ẩn của nhóm. Trước khi nộp chính thức, cả nhóm kiểm tra đủ 6 chặng bằng `python -m simulation.preflight_check` và đối chiếu SHA của `main` với cổng nộp bài. Nam nộp bản đã thống nhất.


