import argparse
from pathlib import Path
from urllib.parse import urlencode

import qrcode


def build_qr_image(data, box_size=10, border=4):
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white")


def main():
    parser = argparse.ArgumentParser(description="출석체크용 QR 코드 PNG 생성기")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data", help="QR 코드에 넣을 임의의 문자열 또는 URL")
    group.add_argument("--event-id", help="체크인 URL에 포함할 이벤트 ID")
    parser.add_argument(
        "--base-url",
        default="http://localhost:5000",
        help="--event-id 사용 시 서버 기본 URL (기본값: http://localhost:5000)",
    )
    parser.add_argument(
        "--output",
        "-o",
        default="attendance_qr.png",
        help="저장할 PNG 파일 경로 (기본값: attendance_qr.png)",
    )
    parser.add_argument("--box-size", type=int, default=10, help="QR 모듈 픽셀 크기")
    parser.add_argument("--border", type=int, default=4, help="QR 테두리 여백")
    args = parser.parse_args()

    if args.event_id:
        base = args.base_url.rstrip("/")
        data = f"{base}/checkin?{urlencode({'event_id': args.event_id})}"
    else:
        data = args.data

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = build_qr_image(data, box_size=args.box_size, border=args.border)
    img.save(out_path)
    print(f"QR 코드가 저장되었습니다: {out_path} ({data})")


if __name__ == "__main__":
    main()
