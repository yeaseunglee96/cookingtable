import type { SpotKey } from "./capturespot";

// confirmed: the person pressed "맞아요" (S15P31E109-309 v1 5절), so it differs from a step nobody looked at
// key: the second that best shows this step, from reading the video (S15P31E109-432); without it the photo is taken 60 % in
export type Step = { label: string; start: number; end: number; wrong?: boolean; edited?: boolean; confirmed?: boolean; thumb?: string; key?: number };

// where the steps came from (-511): read from the video / split by the person / the sample's steps made in advance
export type StepOrigin = "read" | "manual" | "sample";

export type Info = { servConfirmed?: boolean; levelConfirmed?: boolean; ingr: string; serv: string; level: string; note: string; tip: string };

export type Upload = { request_id: string; state: string; sent: string; purpose?: "evaluation"; campaign_id?: string; ownerId?: string };

// S15P31E109-891: the card a record was made by following (따라 찍기). key = the card's key, dish = its name when it was followed.
// It lives on this phone only: it is not in anything sent to the team server (see lib/followrec.ts).
export type FollowedFrom = { key: string; dish: string };

// one cooking record; the video itself lives in the device store under the same id
export type Rec = {
  id: string; dish: string; date: string; duration: number; steps: Step[];
  train: boolean; mark: boolean; mime: string; evaluationCampaignId?: string; bytes?: number; info?: Info; upload?: Upload; uploadNote?: string;
  sample?: boolean; // 체험용 샘플 영상: 기록장에 저장하지 않고 서버로도 보내지 않음
  // how the steps were confirmed (S15P31E109-363, 진미리): "all" = one 모두 맞아요 tap, "step" = looked at step by step
  confirmMode?: "all" | "step";
  restored?: boolean; // brought back from the team server on another phone: the recipe only, the video stayed on the old phone (S15P31E109-351)
  cover?: number; // step whose photo is the record's cover (사진 바꾸기); missing = last step
  coverPhoto?: string; // a photo picked from the album for the cover (-389); wins over cover. Also the cover a restored record got from the team server (-692)
  // -692: the cover the team server has for this record. coverSent = the picture (coverThumb) it was made from, so a changed cover is sent again
  // and the same one only once; coverBad = a picture the server refused for good (not sent again; cleared when the record is sent again)
  coverSent?: string; coverBad?: string;
  // S15P31E109-972: the recipe info `info` is kept on the team server too (lib/infosync.ts). infoSent = what the server has (the stamp of the info it was sent, or came back with
  // on a restore), so the same info is sent once and a changed one again; infoBad = a text the server refused for good (not sent again until it changes)
  infoSent?: string; infoBad?: string;
  origin?: StepOrigin; // -511: where the steps came from (missing on records saved before)
  made?: string; // -511: when the steps were made (ISO time on this phone)
  spot?: SpotKey; // S15P31E109-873: where the phone stood when this was filmed (위에서 / 옆에서 / 도마 앞), chosen on 촬영 준비. Kept on this phone only: it is not in what is sent to the team server
  followedFrom?: FollowedFrom; // S15P31E109-891: "따라 한 요리 · 원본 이름": the card this was made by following with 따라 찍기. This phone only, like spot: not sent to the team server
  readOwnerSubject?: string; // 분석 요청 때의 계정 식별자. 토큰 자체는 저장하지 않는다.
  readId?: string; // -527: the server reading that made these steps (read_id); missing when split by hand or the sample
  readModel?: string | null; // -527: the model that actually answered that reading (the server's word, null if none did)
  postVer?: string; // -527: readsteps.ts version that turned the reading into steps
  firstSteps?: { label: string; start: number; end: number }[]; // -527: the steps as first shown, before any fix (draft for ratings)
  stepRev?: number; // step revision the app service has for this record (0 or missing = never sent)
  ownerOf?: string; // S15P31E109-757: the server account (user id) this record belongs to, set when it is sorted for a connected account
  guest?: boolean; // -757: kept on this phone after its account was deleted ("이 휴대폰의 기록은 남아요"): no account's, taken on by the next login
  // -562: the video sits on the team server for 로보터블. It is set the moment the server registers the upload (done=false: bytes
  // may be there but the upload did not finish) and done=true once the server has confirmed the whole file. While it is set, turning
  // consent off or deleting the record must first reach the server, which deletes the video itself (see delivery.ts)
  delivery?: { upload_id: string; at: string; done: boolean };
};

// a bundled asset: a module id on native; on web a URL string (video) or {uri} object (image)
export type Asset = number | string | { uri: string };

// a card shown in 둘러보기 / 요리 모드: a team feed video or my record
export type Card = { key: string; dish: string; by: string; duration: number; steps: Step[]; video?: Asset; cover?: Asset; portrait?: boolean; letterbox?: boolean; recId?: string };
