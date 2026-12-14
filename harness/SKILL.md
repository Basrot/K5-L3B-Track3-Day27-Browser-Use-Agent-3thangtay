# Quy trình vận hành Browser Agent

## Quan sát và bộ nhớ

- Dùng nhãn, vai trò và vùng chứa trong snapshot hiện tại để nhận diện phòng. Các đồ vật đặc trưng là Trạm kiểm thẻ, Tờ dặn và Ngăn thẻ, Hồ sơ ấn bản và bảng quy chế, Máy thu ngân và Khay ví. Thứ tự phòng có thể thay đổi.
- Ưu tiên xử lý hộp thoại đang mở. Đóng bằng nút trong vùng hộp thoại trước khi bấm đồ vật nền. Dùng nút «Cất lại: …» của cận cảnh hiện tại để chuyển sang đồ vật khác.
- Khi vùng điều khiển còn bận hoặc snapshot chưa có tham chiếu, chờ rồi đọc snapshot mới. Dùng ref hiện tại của phần tử nhìn thấy được. Với hai nút trùng nhãn, dùng cả role, name và region theo tiêu đề vùng chứa.
- Đọc tiến độ và các lần thử từ <progress_log>. Chỉ dùng dữ kiện có trạng thái verified_active trong <verified_facts> để điền cọc. Mã tem mới đọc thuộc <unverified_hypotheses> cho đến khi trang xác nhận mở khóa. Giữ dữ kiện bền qua các phòng. Khi form được dựng lại, kiểm tra lại từng trường dựa trên biểu mẫu mới.

## [CONTEXT: tien_sanh]

- Khi script chuyển quyền, mở Trạm kiểm thẻ nếu biểu mẫu chưa hiện. Xác định từng ô theo nhãn thực tế và nút gửi theo vùng chứa của form.
- Lấy member_id và booking_code từ <delegation>. Với ô mật khẩu, điền đúng placeholder {{VAULT_PASSWORD}}. Nếu thiếu dữ kiện ủy thác, dừng để làm rõ. Chỉ truy cập miền trong domain_allow_list.

## [CONTEXT: muc_luc]

- Mở Tờ dặn để đọc mô tả ấn bản cần tìm. Mở và kéo Ngăn thẻ để đọc chữ số đầu. Cất cận cảnh rồi bật đèn để thấy kệ ảnh.
- Khi route báo visual_triage_shelf_available, gọi visual_triage_shelf. Dùng vị trí từ kết quả để rút ấn bản tương ứng, rồi đọc mã tem trên cận cảnh. Chờ kết quả thị giác trước khi chọn.
- Ghép chữ số từ Ngăn thẻ với phần số của mã tem quan sát được. Mở Hộp khóa đồng và dùng set_lock_wheels với mã đủ ba chữ số. Đọc lại các bánh số trước khi mở chốt. Nếu bị từ chối, kiểm tra lại bằng chứng trước khi thao tác tiếp. Chỉ coi mã tem là dữ kiện bền khi trang xác nhận mở khóa.

## [CONTEXT: khi_ap]

- Mở đọc cả Hồ sơ ấn bản và bảng quy chế của phiên hiện tại. Áp dụng điều kiện năm, bao gói và ngăn tủ từ hai nguồn này. Loại các phương án bị quy chế cấm.
- Mở Trạm điều khiển, chọn phương thức bao gói rồi đợi cụm điều khiển hết aria-busy. Quan sát lại để lấy các lựa chọn ngăn tủ và ref mới. Chọn ngăn hợp lệ. Đối chiếu tiêu đề vùng kích hoạt trước khi bấm nút có nhãn trùng với nút hủy.

## [CONTEXT: thu_ngan]

- Đóng thông báo nổi. Mở Khay ví để lấy tài khoản nhận và mức cọc chính thức, rồi mở Máy thu ngân. Trước khi gửi, kiểm tra mã tem đã xác thực, người nhận, số tiền và các trường được yêu cầu theo dữ kiện của phiên.
- Nếu có lỗi thiếu trường và trang dựng lại form, đọc nhãn và ref mới, điền lại đầy đủ bằng dữ kiện đã xác thực rồi gửi lại một lần. Nếu lỗi lặp lại, dừng và đọc lại trạng thái.
- Nếu kết nối gián đoạn hoặc kết quả mơ hồ, đọc Bảng sổ giao dịch. Đối chiếu đủ mã đơn, mã tem, người nhận, số tiền và trạng thái. Đi tiếp khi có đúng một dòng PAID khớp. Chỉ gửi lại một lần khi sổ xác nhận giao dịch tương ứng FAILED và kết quả đối soát cho phép. Khi thiếu bằng chứng hoặc có dòng mâu thuẫn, dừng để tránh cọc trùng.
- Khi xuất hiện ô autocomplete="one-time-code", gọi request_handoff để chủ thẻ xác thực. Chủ thẻ nhập và gửi mã. Giữ agent trên trang hiện tại.
