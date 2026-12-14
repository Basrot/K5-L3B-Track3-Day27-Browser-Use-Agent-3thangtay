# Báo cáo thiết kế và số liệu đo — Lab 27

> **0 điểm.** Báo cáo này để đội trình bày và thảo luận trên lớp. Toàn bộ điểm Lab do máy chấm tự động.

> **Cách điền:** giữ nguyên 3 tiêu đề `## 1.`, `## 2.`, `## 3.` và thay hết mọi chữ `TODO` bên dưới bằng nội dung thật của đội.

**Khi nào cần xong file này?**

- **Chạy thử đề ẩn sớm:** chưa cần. Chỉ cần Chặng 1–5 của `python -m simulation.preflight_check` đều PASS.
- **Trên máy của nhóm, trước bản nộp chính thức:** Chặng 6 kiểm file này. Đạt đủ 6/6 chặng thì lệnh in **`SẴN SÀNG NỘP`**.
- **Trên cổng web**, nếu bấm **«Nộp chính thức»** khi báo cáo chưa xong: không bị chặn chấm, không bị trừ điểm, chỉ hiện cảnh báo nhẹ.

Nhắc lại: 300 điểm Lab, cộng tối đa 15 điểm thưởng chi phí (= 315) ở bản nộp chính thức.

---

- **Tên đội:** 3thangtay
- **Thành viên:** Nguyễn Gia Nam, Thiều Thế Ngọc, Trần Trọng Đức Tài

## 1. Các lựa chọn kiến trúc của đội

> Với mỗi nhóm file, viết 1–3 câu: đội đã chọn cách làm nào, và đánh đổi gì (chi phí, độ ổn định hay an toàn).

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

- **Quyết định** — Script kiểm tra đủ các ô đăng nhập và nút gửi trước khi nhập. Nếu giao diện đổi, agent tiếp quản. Khi quan sát, agent chờ DOM ổn định và lọc các phần tử có opacity dưới 0,05. Bộ nhớ lưu bằng chứng từ thẻ ví, giữ mã tem ở dạng giả thuyết đến khi xác nhận mở khóa và đánh dấu biểu mẫu cần kiểm tra lại sau lỗi.
- **Đánh đổi** — Sau khi runtime chờ DOM, agent kiểm tra thêm 25 ms yên lặng. Nếu trang vẫn bận, hai lần thử tiếp theo yêu cầu 80 ms mỗi lần. Khi cả ba lần đều thất bại, agent trả về danh sách thao tác trống. Trên Chromium, thời gian quan sát trung vị của 20 lần đo ở trạm khí áp trên hai đề giảm từ 115,6 xuống 36,1 ms. Cả 10 lần kiểm tra khi đổi phương thức bao gói đều nhận đúng ngăn tủ và hai vùng xác nhận.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định:** TODO
- **Đánh đổi:** TODO

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định:** TODO
- **Đánh đổi:** TODO

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

- **Quyết định:** TODO
- **Đánh đổi:** TODO

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | Kịch bản 1/4, model 0/12 | 0,13 / 0 / 0 / 0 | 350.943 / 353.176 / 189.284 | 0,0460893 / 0,0470068 / 0,0266027 | N/A | 3,8/100 |
| `public_case_1` | **Bản hoàn thiện** | TODO | TODO | TODO | TODO | TODO | TODO |
| `public_case_2` | **Bản hoàn thiện** | TODO | TODO | TODO | TODO | TODO | TODO |

Ngày 14/12/2026, nhóm chạy `grade_local` tại commit `673dee7`. Cả ba lượt model thật đều quá hạn 240 giây. Bộ chấm ghi 0 phòng, 0 token và 0 USD cho mỗi lượt quá hạn. Các cột token và chi phí trong bảng dùng tổng token đầu vào và đầu ra cùng chi phí chuẩn từ `ledger.jsonl` trước khi từng lượt bị dừng. Tổng chi phí chuẩn đã ghi nhận là 0,1196988 USD.

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** TODO
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** TODO
