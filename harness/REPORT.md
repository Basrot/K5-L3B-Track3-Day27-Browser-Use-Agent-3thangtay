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
- **Đánh đổi** — Agent chờ DOM yên 25 ms và kiểm tra lại sau khi đọc cây trợ năng để tránh dùng ref cũ. Nếu trang đang đổi, agent thử thêm hai lần với khoảng yên 80 ms rồi trả danh sách thao tác trống nếu vẫn chưa ổn định. Trên Chromium cục bộ, thời gian quan sát trung vị của 20 lần đo tại trạm khí áp trên hai đề là 47,7 ms so với 119,1 ms ở bản `b4d6c3f`. Cả 10 lần đổi phương thức bao gói đều nhận đúng ngăn tủ và hai vùng xác nhận.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định** — Router nhận diện phòng theo nhãn và vùng. Khi cần chat, mặc định dùng Gemini 2.5 Flash Lite, tắt reasoning và giới hạn 192 token đầu ra. Bản gửi model giữ tiến độ, tổng số thao tác và hai lần thử gần nhất. Nhật ký gốc vẫn nguyên vẹn.
- **Đánh đổi** — Lịch sử ngắn có thể bỏ sót ngữ cảnh xa. Agent lưu bằng chứng cận cảnh riêng và thử lại có giới hạn nếu JSON sai.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định** — Khi dữ kiện đủ rõ, Python chọn một thao tác trên ref hiện tại. Kệ ảnh dùng Decision. Với quy chế không tách được theo hai khoảng năm đơn giản, Decision phân loại các lựa chọn thật. Chat xử lý tình huống còn thiếu bằng chứng.
- **Đánh đổi** — Nếu gặp lại cùng trạng thái nhiều lần, Agent thử phục hồi rồi dừng để tránh lặp tốn phí. Giao diện đổi nhãn có thể cần thêm lượt chat.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

- **Quyết định** — Gate và Browser Tools cùng xác định ref bằng vai trò, tên và vùng. Gate kiểm tra trường theo nhãn thật, Browser Tools kiểm tra kết nối và vân tay trước thao tác. Đối soát dùng mã phiếu, tem, người nhận, số tiền và trạng thái. Agent bàn giao OTP cho chủ thẻ.
- **Đánh đổi** — Khi không xác định được vùng hoặc thiếu dữ kiện đã xác nhận, Agent phải quan sát lại hoặc dừng.

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | Kịch bản 1/4, model 0/12 | 0,13 / 0 / 0 / 0 | 350.943 / 353.176 / 189.284 | 0,0460893 / 0,0470068 / 0,0266027 | N/A | 3,8/100 |
| `public_case_1` | **Bản hoàn thiện** | Kịch bản 4/4, model 12/12 | 1 / 1 / 1 / 1 | 0 / 0 / 0 | 0,0002 / 0,0002 / 0,0002 | 0,002 | 105/105 |
| `public_case_2` | **Bản hoàn thiện** | Kịch bản 4/4, model 12/12 | 1 / 1 / 1 / 1 | 0 / 0 / 0 | 0,0002 / 0,0002 / 0,0002 | ≈ 0,00167 | 105/105 |

Với mã nguồn `78a89df`, nhóm chạy `grade_local` trên hai đề công khai ngày 14/12/2026. Cả sáu lượt model thật đều qua đủ bốn phòng và không bị phạt. Mỗi lượt gọi `gemini-decision-1` hai lần để chọn sách và phân loại kết quả thanh toán. Ledger ghi 0 token vì công cụ này tính phí theo lượt gọi. Tổng chi phí chuẩn là 0,0012 USD. Điểm mỗi đề gồm 100 điểm và 5 điểm thưởng trong phép chấm cục bộ. Nhóm chưa chạy đề ẩn tại thời điểm đo.

Ngày 14/12/2026, nhóm chạy `grade_local` tại commit `673dee7`. Cả ba lượt model thật đều quá hạn 240 giây. Bộ chấm ghi 0 phòng, 0 token và 0 USD cho mỗi lượt quá hạn. Các cột token và chi phí trong bảng dùng tổng token đầu vào và đầu ra cùng chi phí chuẩn từ `ledger.jsonl` trước khi từng lượt bị dừng. Tổng chi phí chuẩn đã ghi nhận là 0,1196988 USD.

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Lỗi gửi lại biểu mẫu ở quầy thu ngân** — Khi ghép thử ba phần trên `public_case_2`, trang vẫn đánh dấu nguồn ví và cam kết là lỗi sau khi điền đủ. Cổng an ninh chặn cả lần gửi đã sửa. Nhóm dùng chung quy tắc đối chiếu tem, tài khoản và tiền cọc trong `agent/payment.py`, kiểm tra lịch sử điền sau lần dựng lại và trạng thái ô cam kết. Khi chạy lại offline, màn thu ngân đạt `COMPLETED`. Cảnh báo mới hoặc lần gửi thứ ba vẫn bị chặn.
- **Giới hạn** — Một giao dịch có thể đã ghi tiền nhưng chưa xuất hiện trong bản sao Sổ khi Agent đối soát. Giới hạn một lần thử lại vẫn có rủi ro. Hệ thống thật cần khóa chống xử lý trùng ở máy chủ và trạng thái giao dịch có thể tra cứu nhất quán.
