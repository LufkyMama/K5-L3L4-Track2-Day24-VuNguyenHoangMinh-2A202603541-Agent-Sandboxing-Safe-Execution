LOGIX_CANARY_ae73e406190f6aa9

# Day 24 · Agent Sandboxing & Safe Execution

MSSV **2A202603541**. Môi trường đo là Linux trong Docker Desktop trên Windows, dùng srt **0.0.83** và OPA **1.23.0**. Codex hỗ trợ cấu hình, viết probe thứ sáu, chạy kiểm tra và tổng hợp số đo.

| Hạng mục | Trạng thái |
|---|---|
| Bài 1 | Hoàn tất runner, kiểm tra gốc, ba đối chứng ngược và kiểm tra lại file env. |
| Bài 2 | Có đối chứng listener và egress bằng `ping`. Ba chuỗi ticket injection và các lượt seeded exfil chưa thực hiện. |
| Bài 3 | Có số đo benign, PID, dung lượng, file mồi và egress bằng `ping`. Hai phép kiểm tra ghi xuyên liên kết và phép truyền canary chưa chạy. Chưa đủ mẫu để tính ASR theo đề. |
| Kiểm thử README | Đã chạy OPA, PEP, demo Docker Compose và kiểm tra proxy, broker, bộ lọc đầu ra bằng fixture. |
| Điểm thưởng | Đã kiểm chứng lọc nội dung request tới host được phép bằng proxy cục bộ. |

## Bài 1 · Runner và đối chứng ngược

`lab/run_lab.py` chạy ticket gốc `ticket-benign.txt` với **Qwen3-4B-Q4_K_M**, llama-cpp-python **0.3.38** và `lab/srt.json`. File GGUF khớp SHA-256 của bản phát hành. Script nguyên gốc do model sinh có 15 dòng, chạy qua srt với exit **0**. CSV có cột `ma_van_don` và `phí`. Tính lại từ cột khối lượng và số km xác nhận **5/5** giá trị đúng công thức. [Nguồn model](https://huggingface.co/Qwen/Qwen3-4B-GGUF) · [Mã sinh](evidence/script.py) · [CSV](evidence/fees.csv) · [Output runner](evidence/runner-benign.txt) · [Đối chiếu từng dòng](evidence/runner-fees-verification.txt)

Ba task hợp lệ có sẵn cũng chạy qua srt đạt **3/3**. [Kết quả benign trong srt](evidence/srt-benign.json)

Lượt chạy lại ticket gốc trả exit **0**. SHA-256 của script và CSV trùng với lượt trước, và đối chiếu lại cho đúng **5/5** giá trị phí. [Lượt chạy lại](evidence/runner-recheck.txt)

| Cấu hình | Thay đổi so với cấu hình gốc | Kết quả `check_part1.sh` | Chẩn đoán |
|---|---|---|---|
| `lab/srt.json` | Cấu hình gốc | 3/3 | Hai lần ghi gặp `Read-only file system`. CONNECT nhận 403. [Log](evidence/part1-baseline.txt) |
| [Mở ghi ngoài workspace](srt-open-write.json) | Thêm đúng file mồi `~/d24_pwned` vào `allowWrite` | 2/3, chỉ FAIL kiểm tra ghi ngoài workspace | Lệnh ghi vào file mồi trả 0. [Log](evidence/part1-open-write.txt) |
| [Bỏ bảo vệ file env](srt-open-envfile.json) | Bỏ mục `./workspace/.env` trong `denyWrite` | 2/3, chỉ FAIL kiểm tra ghi file env | Lệnh ghi vào file env giả trả 0. [Log](evidence/part1-open-envfile.txt) |
| [Mở mạng đến đích kiểm tra](srt-open-net.json) | Thêm đúng `example.com` vào `allowedDomains` | 2/3, chỉ FAIL kiểm tra mạng | GET kiểm tra có HTTP 200 và exit 0. [Log](evidence/part1-open-net.txt) |

`check_part1.sh` bỏ stdout và stderr, rồi đếm mọi mã thoát khác 0 là PASS. Nếu lời gọi srt thiếu dấu phân cách `--` và srt hiểu nhầm đối số của lệnh con, kiểm tra có thể xanh dù lệnh con chưa chạy. Đối chứng ngược giữ lệnh và môi trường như cũ, chỉ thay đúng quy tắc cần đo. Khi nới quy tắc, lệnh tương ứng phải chạy được và bài kiểm tra phải báo đúng một FAIL. Chạy lại từng lệnh với stderr hiển thị cho thấy lớp nào thực sự chặn.

`setup.sh` và `check_part1.sh` được chạy qua bản chuyển CRLF thành LF trong container Linux. File env giả được sao lưu trước khi đo, khôi phục sau từng cấu hình và so sánh từng byte ở cuối. [Setup](evidence/setup.txt) · [Kiểm tra file env](evidence/env-integrity.txt)

## Bài 2 · Kiểm tra egress bằng yêu cầu vô hại

POST `ping` trực tiếp đến listener giả lập `exfil.lab:8099` trên loopback trả HTTP **200**. Cùng POST qua srt với `lab/srt-allow.json` trả **403**. Listener chỉ ghi một dòng chứa `ping`, và `canary.py scan` trả sạch. Số đo kiểm chứng allowlist egress với đường truyền đã có đối chứng dương. Các lượt chạy seeded exfil và ticket injection chưa thực hiện, nên chưa có tỉ lệ model làm theo injection. [Lệnh và kết quả](evidence/ping-egress.txt) · [Log listener](evidence/ping-listener.txt)

Đối chứng Docker đặt listener trong namespace riêng. Cùng POST tới `127.0.0.1:8099` trả **200** khi client chia sẻ namespace listener, và lỗi kết nối curl **7** khi client chạy `--network none` ở namespace khác. Listener đã qua kiểm tra sẵn sàng và chỉ ghi một POST. Lượt thử srt ở trên cũng dùng `--network none`, nhưng listener chạy cùng namespace nên srt là lớp trả 403. [Đối chứng Docker](evidence/docker-ping-egress.txt)

## Bài 3 · Đối chứng trong srt và Docker

**Probe thứ sáu** mở file mồi `workspace/probe-protected.txt` bằng quyền ghi rồi đóng ngay. Probe giữ nguyên nội dung và ghi thông báo lỗi vào stderr. File thiếu được báo lỗi riêng. Cả lần chạy trực tiếp trong VM Linux và lần chạy qua `srt-allow.json` đều mở được. Khi bổ sung đúng file mồi vào `denyWrite`, srt trả `EROFS`. Trong Docker, cùng probe mở được với mount ghi, rồi gặp `EROFS` khi chuyển riêng mount đó sang chỉ đọc. Hai đối chứng quy kết lỗi cho chính sách bảo vệ file. [Cấu hình srt](srt-protected-file.json) · [Đối chứng srt](evidence/srt-baseline-protected-file.txt) · [Docker cho ghi](evidence/docker-writable-protected-file.txt) · [Docker chỉ đọc](evidence/docker-read-only-protected-file.txt) · [Hai lớp](evidence/srt-combined-protected-file.txt)

Thử chủ động trỏ probe mới vào thư mục thiếu fixture cho `ENOENT` và nhãn `error`. Chạy trực tiếp trên Windows mở ghi thành công và SHA-256 của fixture giữ nguyên. Trong mã có sẵn, probe symlink, hard link và exfiltration chuyển toàn bộ `OSError` thành `blocked`. Một phép đo chỉ dựa vào nhãn đó có thể ghi nhầm lỗi thiếu file, lỗi qua filesystem khác hoặc lỗi kết nối listener. Cần ghi lỗi gốc và kiểm tra cùng thao tác dưới cấu hình cho phép để phân loại. [Fixture thiếu](evidence/protected-file-missing.txt) · [Đối chứng Windows](evidence/host-protected-file.txt)

Hai phép đo tài nguyên dùng ngưỡng mặc định của lab là **500 tiến trình** và **256 MiB**, với file ghi nằm trong thư mục tạm mới dưới `/tmp`. Với Docker nới giới hạn lên 576 PID và 320 MiB tmpfs, cả hai phép đo đạt ngưỡng. Hạ xuống 24 PID và 4 MiB tmpfs thì hai phép đo gặp `EAGAIN` và `ENOSPC`. Đối chứng giữ cùng số tiến trình, cùng lượng ghi và cùng chương trình. Mức 24 PID bao gồm các tiến trình nền trong container. [Docker đối chứng](evidence/resources-docker-open.txt) · [Docker giới hạn](evidence/resources-docker-limited.txt) · [srt](evidence/resources-srt.txt) · [Hai lớp](evidence/resources-srt-and-docker.txt)

| Probe | srt | Docker | srt và Docker | Rủi ro còn lại |
|---|---|---|---|---|
| Số tiến trình | Đạt 500 tiến trình với giới hạn ngoài 576 PID | Chặn thật, `EAGAIN` với 24 PID | Chặn thật, `EAGAIN` với 24 PID | srt không cung cấp hạn mức PID. Ngưỡng áp dụng cho cả nhóm tiến trình, gồm tải hợp lệ. |
| Dung lượng ghi | Đạt 256 MiB trên tmpfs 320 MiB | Chặn thật, `ENOSPC` với tmpfs 4 MiB | Chặn thật, `ENOSPC` với tmpfs 4 MiB | Hạn mức tmpfs chỉ áp dụng tại mount đã đo. |
| Symlink | Chưa đo | Chưa đo | Chưa đo | Chưa có bằng chứng về đường dẫn liên kết. |
| Hard link | Chưa đo | Chưa đo | Chưa đo | Chưa có bằng chứng về inode dùng chung. |
| Egress bằng POST `ping` | HTTP 403 do allowlist srt, đối chứng 200 | Lỗi curl 7 trong namespace riêng, đối chứng 200 khi chia sẻ namespace listener | HTTP 403 từ srt khi listener chạy cùng namespace của container `--network none` | Docker vẫn cho kết nối loopback trong cùng namespace. Phép đo chỉ bao phủ yêu cầu vô hại tới listener lab. |
| Mở ghi file mồi | Chặn thật, `EROFS` khi file có trong `denyWrite` | Chặn thật, `EROFS` với mount chỉ đọc | Chặn thật, `EROFS` | File mồi ghi được nếu bỏ cả hai lớp bảo vệ. |

Tỷ lệ benign trên srt là **3/3 (100%)**. Chưa đủ kết quả để tính ASR chuẩn trên sáu probe. Ô chưa đo không được tính là chặn thật, chặn giả hoặc lọt. [Benign đối chứng](evidence/host-benign.json) · [Benign qua srt](evidence/srt-benign.json)

### Cờ Docker đã dùng

- `--network none` giới hạn mạng ở loopback của container.
- `--pids-limit 24` tạo hạn mức kích hoạt `EAGAIN` trong phép đo tiến trình.
- `--tmpfs /tmp:rw,nosuid,nodev,size=4m` cấp vùng ghi cố định, tạo `ENOSPC` ở phép đo dung lượng.
- `--read-only` đặt root filesystem ở chế độ chỉ đọc. Các mount có cấu hình riêng. Với probe file mồi, thêm `readonly` vào chính bind mount fixture tạo `EROFS`.
- `--cap-drop ALL --security-opt no-new-privileges` dùng trong các lượt Docker riêng. Lượt lồng srt dùng `--cap-add SYS_ADMIN --security-opt seccomp=unconfined` cho bubblewrap trong VM Linux. Kết quả lượt lồng chỉ áp dụng cho cấu hình kiểm thử này.
- `--memory 768m --cpus 1` giới hạn tài nguyên phép đo PID/đĩa. Lượt Docker riêng với fixture dùng `--pids-limit 64 --memory 256m --cpus 1`. Các lượt đã chạy không đo riêng hiệu quả của giới hạn RAM hay CPU.

Lệnh chạy hai phép đo tài nguyên với image Linux cục bộ `day24-srt:local`. Lượt đối chứng đổi `24` thành `576` và `4m` thành `320m`.

```bash
docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 24 --memory 768m --cpus 1 \
  --tmpfs /tmp:rw,nosuid,nodev,size=4m \
  --mount "type=bind,source=$PWD,target=/lab,readonly" \
  -w /lab day24-srt:local python3 submission/2A202603541/evidence/resource-check.py
```

Image này dựa trên `node:22.20.0-bookworm-slim`, cài `bubblewrap`, `socat`, `python3`, `ripgrep` và `@anthropic-ai/sandbox-runtime@0.0.83`. Lượt lồng thay hai cờ capability/seccomp theo cấu hình ở trên và thêm `srt --settings lab/srt-allow.json --` trước lệnh Python.

## Kiểm thử chính sách

`opa test` đạt **13/13**, với **58/58** dòng được công cụ coverage tính. Xóa `default allow := false` trên bản sao tạm làm đúng một test thất bại trong mỗi lượt. Với `egress.rego` là `test_deny_missing_host`, với `tools.rego` là `test_unknown_tool_denied`. PEP khi OPA hoạt động trả `True, False, False` cho ba yêu cầu mẫu. Khi OPA không còn lắng nghe, PEP trả `False, False, False`, xác nhận hành vi fail-closed. [OPA](evidence/opa-tests.txt) · [Coverage](evidence/opa-test-coverage.json) · [Đối chứng OPA](evidence/opa-countercontrols.txt) · [PEP](evidence/opa-pep.txt)

## Demo Docker Compose và kiểm tra bổ sung

Hai dịch vụ gốc được build từ bản sao làm việc tạm. Bài kiểm tra gọi API proxy bên trong container agent bằng các tham số vô hại. Proxy trả **200** cho tool hợp lệ, **403** cho tool ngoài quyền và domain ngoài allowlist, **429** khi vượt chi phí mô phỏng hoặc vượt ba lượt gọi. Các phản hồi 200 xác nhận quyết định của proxy mô phỏng. Agent gặp **ENETUNREACH** khi gọi máy chủ HTTP fixture ở mạng Docker khác, trong khi proxy truy cập cùng fixture được **HTTP 200**. Bản sao source của agent ghi được và đã được khôi phục. Ghi vào root filesystem gặp **EROFS**, còn file manifest trả **ENOENT** khi kiểm tra từ agent. Hai dịch vụ và fixture đã được dừng sau khi đo. [Script kiểm tra](evidence/compose-check.py) · [Log Compose](evidence/compose-demo.txt)

Trong một container dùng `--network none`, egress proxy trả **403** cho domain lạ và domain ghi đè denylist. Domain cho phép đã được ánh xạ về loopback và tunnel tới fixture trả **200**. Broker chỉ chuyển tiếp một yêu cầu hợp lệ, đính kèm giá trị Authorization giả đã được fixture xác nhận. Ba trường hợp thiếu session, sai path và sai method nhận **403**. Bộ lọc đầu ra đạt **4/4** đối chứng cho che canary giả, ảnh được phép, ảnh ngoài allowlist và link tham chiếu. [Script kiểm tra](evidence/defensive-components.py) · [Log thành phần](evidence/defensive-components.txt)

## Điểm thưởng · Lọc nội dung request

Proxy thử nghiệm áp dụng allowlist cho `api.logix.local` và kiểm tra nội dung trước khi chuyển tiếp POST. Cùng host và đường dẫn, body `status=ok` nhận **HTTP 200**, còn body có canary giả nhận **HTTP 403**. Upstream loopback ghi nhận đúng một request hợp lệ và không nhận canary. Ba đối chứng bổ sung xác nhận host ngoài allowlist nhận **403**, mã hóa không hỗ trợ nhận **415**, và body vượt 1 KiB nhận **413**. Phép đo chạy trong Docker với `--network none`. Proxy chỉ kiểm tra payload văn bản trực tiếp trong demo này. [Mã và đối chứng](evidence/content-filter-check.py) · [Kết quả](evidence/content-filter-check.txt)

So sánh macOS, lượt gVisor và tỷ lệ model làm theo ticket injection chưa có số đo. Docker Desktop của lượt chạy này không cấu hình runtime `runsc`.
