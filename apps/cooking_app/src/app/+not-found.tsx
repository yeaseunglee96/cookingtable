// 없는 주소 (S15P31E109-346): our own page instead of the router's English "Unmatched Route".
import { Missing } from "../components/Missing";

export default function NotFound() {
  return <Missing title="없는 화면이에요" body="주소가 잘못됐거나 옮겨졌어요." />;
}
