"""Render landmark research by city, independently of review status."""
import html
import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit, urlencode

REVIEW_STATES = {"검토 중": "review", "선정": "selected", "제외": "excluded"}
PRIORITIES = {"추천": 1, "검토": 2, "보류": 3}
COORDINATE_MAP_LABELS = {"coordinate_matched": "지도 (좌표)", "coordinate_candidate": "지도 (후보)"}
LANDMARK_TYPES = {
    "shared-model": ("공통 모델", "공통 배치용 모델"),
    "building": ("Building", "일반 건축물"),
    "tower": ("Tower", "타워"),
    "mosque": ("Mosque", "모스크"),
    "heritage": ("Heritage", "역사 건축물"),
    "infra": ("Infra", "기반 시설"),
    "government": ("Government", "관공서"),
    "complex": ("Complex", "복합 단지"),
    "event-venue": ("Event Venue", "행사 시설"),
    "sculpture": ("Sculpture", "조형물"),
}
CITIES = (
    ("riyadh", "Riyadh", "King Fahd Road 주변·별도 지정·권역 확장 건축물 · 조형물"),
    ("jeddah", "Jeddah", "랜드마크 건축물 · 조형물"),
)


def esc(value):
    return html.escape(str(value), quote=True)


def source_label(url):
    host = urlsplit(url).hostname or "출처"
    if host == "support.google.com":
        google_guides = {
            "/maps/answer/3094088": "Google 지도 · 위성영상 가림 안내",
            "/earth/answer/6327779": "Google Earth · 영상 수집 안내",
        }
        if label := google_guides.get(urlsplit(url).path.rstrip("/")):
            return label
    if host == "www.linkedin.com" and urlsplit(url).path.startswith("/posts/al-babtain-power-telecommunication-co-_"):
        return "Al-Babtain · 시공사 공식 게시물"
    if host == "www.radissonhotels.com":
        path = urlsplit(url).path.rstrip("/")
        if path.endswith("/contact"):
            return "Radisson · 위치 안내"
        if "/corporate/media/press-releases/" in path:
            return "Radisson · 개관 보도자료"
        return "Radisson · 호텔 공식"
    labels = {
        "www.skyscrapercenter.com": "Skyscraper Center",
        "saudipedia.com": "Saudipedia",
        "rsp.design": "RSP · 설계사",
        "motoon.com.sa": "Motoon · 운영사",
        "www.hilton.com": "Hilton · 호텔 공식",
        "www.csbe.org": "CSBE · 건축 연구",
        "s3.eu-central-2.wasabisys.com": "Alkhabeer · 자산평가 보고서",
        "www.alkhabeer.com": "Alkhabeer · 공식 자료",
        "www.gmwmimarlik.com": "GMW · 설계사",
        "www.robertbird.com": "Robert Bird Group · 구조 설계사",
        "www.riyadhairports.com": "Riyadh Airports · 공항 운영사",
        "riyadh.saudigermanhealth.com": "Saudi German Health · 병원 공식",
        "abha.saudigermanhealth.com": "Saudi German Health · 공식 공지",
        "ihcc.sa": "IHCC · 설계·시공",
        "arabsstock.com": "Arabsstock · 현장 사진",
        "alslighting.com": "ALS · 설계사",
        "www.socotec.es": "SOCOTEC · 구조 설계사",
        "www.lamp.es": "Lamp · 조명 공급사",
        "www.openstreetmap.org": "OpenStreetMap · 건물 위치",
        "zfp.com": "ZFP · 설계사",
        "www.sabic.com": "SABIC · 기업 공식",
    }
    return labels.get(host, host.removeprefix("www."))


def link(url, label, class_name=""):
    if urlsplit(url).scheme not in {"https", "http"}:
        raise ValueError(f"Unsupported research URL: {url}")
    return (f'<a class="{class_name}" href="{esc(url)}" target="_blank" '
            f'rel="noopener noreferrer">{esc(label)} <span aria-hidden="true">↗</span></a>')


def load_candidates(root):
    folder = root / "research"
    map_records = json.loads((folder / "map-links.json").read_text(encoding="utf-8"))["candidates"]
    riyadh = json.loads((folder / "phase1-king-fahd-road/candidates.json").read_text(encoding="utf-8"))
    jeddah = json.loads((folder / "phase1-jeddah/candidates.json").read_text(encoding="utf-8"))
    image_file = folder / "phase1-king-fahd-road/images.json"
    images = json.loads(image_file.read_text(encoding="utf-8"))["candidates"] if image_file.exists() else {}
    jeddah_image_file = folder / "phase1-jeddah/images.json"
    jeddah_images = json.loads(jeddah_image_file.read_text(encoding="utf-8"))["candidates"] if jeddah_image_file.exists() else {}
    candidates = []
    for item in riyadh["candidates"]:
        candidates.append({**item, "images": images.get(item["id"], []), "city": "Riyadh", "city_key": "riyadh",
                           "phase_key": {"권역 확장": "extended", "별도 지정": "designated"}.get(item["scope_group"], "phase-1"),
                           "tag": item["road_relationship"],
                           "kind": "sculpture" if item["landmark_type"] == "sculpture" else "building",
                           "sources": [(source_label(url), url) for url in item["sources"]]})
    for item in jeddah["candidates"]:
        candidates.append({**item, "images": jeddah_images.get(item["id"], []), "city_key": "jeddah", "phase_key": "phase-1", "tag": item["type"],
                           "kind": {"건축물": "building", "조형물": "sculpture"}[item["type"]],
                           "review_status": "검토 중" if item["review_status"] == "선정 전" else item["review_status"],
                           # Same recommendation scale, unified wording for the website; not a Tier assignment.
                           "selection_suggestion": {"높음": "추천", "보통": "검토", "낮음": "보류"}[item["visual_recommendation"]],
                           "visual_character": item["character"], "verification_notes": item["followup"],
                           "sources": [(s["title"], s["url"]) for s in item["sources"]]})
    if len({c["id"] for c in candidates}) != len(candidates):
        raise ValueError("Duplicate Research IDs")
    if set(map_records) != {c["id"] for c in candidates}:
        raise ValueError("Research map audit IDs must match the candidate list")
    for item in candidates:
        REVIEW_STATES[item["review_status"]]
        LANDMARK_TYPES[item["landmark_type"]]
        record = map_records[item["id"]]
        if record["status"] not in {"matched", "unresolved", *COORDINATE_MAP_LABELS}:
            raise ValueError(f"Unknown map audit status: {item['id']}")
        if record["status"] == "matched":
            cid = str(record.get("cid", ""))
            if not cid.isdecimal() or record.get("url") != f"https://www.google.com/maps?cid={cid}":
                raise ValueError(f"Invalid audited place link: {item['id']}")
        if record["status"] in COORDINATE_MAP_LABELS:
            lat, lon = record["coordinate_strings"]
            if not (16 <= float(lat) <= 33 and 34 <= float(lon) <= 56):
                raise ValueError(f"Coordinate outside Saudi Arabia: {item['id']}")
            expected = "https://www.google.com/maps/search?" + urlencode({"api": 1, "query": f"{lat},{lon}"})
            if record["url"].replace("/search/?", "/search?") != expected:
                raise ValueError(f"Invalid coordinate map link: {item['id']}")
        item["map_record"] = record
    # N08 was excluded before web admission. Do not import the preliminary exclusion file.
    checked_date = max(riyadh["fact_check_date"], *(c["fact_check"]["date"] for c in candidates),
                       *(c["catalogue_location"]["checked_at"] for c in candidates if c.get("catalogue_location")))
    return sorted(candidates, key=lambda c: (PRIORITIES[c["selection_suggestion"]], c["id"])), checked_date


def render_image_gallery(images):
    figures = []
    for photo in images:
        if photo.get("thumbnail_only"):
            continue
        source_text = link(photo['source_url'], photo['source']) if photo.get('source_url') else esc(photo['source'])
        license_text = (link(photo["license_url"], photo["license"]) if photo.get("license_url")
                        else esc(photo["license"]))
        figures.append(f'''<figure class="research-photo">
          <button class="photo-original" type="button" aria-haspopup="dialog" aria-controls="research-lightbox" aria-label="{esc(photo['alt'])} 크게 보기">
            <img src="../images/{esc(photo['file'])}" alt="{esc(photo['alt'])}" width="{photo['width']}" height="{photo['height']}" loading="lazy" decoding="async"></button>
          <figcaption><p>{esc(photo['caption'])}</p>
            <p class="photo-credit">{source_text} · {esc(photo['kind'])}<br>
              촬영·제작: {esc(photo['photographer'] or '미확인')} · 시점: {esc(photo['date_note'])}<br>
              사용 조건: {license_text} · {esc(photo['processing'])}</p></figcaption></figure>''')
    return '<h5>외형 이미지</h5><div class="photo-gallery">' + "".join(figures) + '</div>' if figures else ''


def render_map_coordinates(map_record):
    if map_record.get("suppress_coordinate_display"):
        return ""
    rows = []
    for place in map_record.get("places") or [map_record.get("coordinate_reference", map_record)]:
        if place["status"] not in {"matched", *COORDINATE_MAP_LABELS}:
            continue
        coordinates = place.get("coordinate_strings")
        if not coordinates:
            continue
        latitude, longitude = coordinates
        if not (16 <= float(latitude) <= 33 and 34 <= float(longitude) <= 56):
            raise ValueError(f"Coordinate outside Saudi Arabia: {coordinates}")
        label = place.get("coordinate_label")
        name = f'<span>{esc(label)}</span>' if label else ""
        rows.append(f'<p class="coordinate-row">{name}<code>{esc(latitude)}, {esc(longitude)}</code></p>')
    if not rows:
        return ""
    return ('<section class="coordinate-record"><h5>위치 확인용 좌표</h5>'
            + "".join(rows)
            + '<p class="coordinate-note">WGS84 · 위도, 경도 · 납품용 정밀 좌표 별도 확인</p></section>')


def render_card(item):
    shared_model = item.get('shared_model', False)
    map_record = item["map_record"]
    catalogue_location = item.get("catalogue_location")
    place_verified = map_record["status"] == "matched"
    coordinate_label = COORDINATE_MAP_LABELS.get(map_record["status"])
    map_url = map_record["url"] if place_verified or coordinate_label else item["map_search_url"]
    map_label = coordinate_label or ("지도" if place_verified else "지도 검색")
    # Catalogue Location is a named area, not a verified sculpture pin. Keep the
    # place audit intact; the user's catalogue view deliberately uses area search.
    if catalogue_location:
        map_url = 'https://www.google.com/maps/search/?' + urlencode({
            'api': 1, 'query': catalogue_location['map_query']
        })
        map_label = '지도 검색'
    suppress_map = (not catalogue_location.get('map_search_available', True) if catalogue_location
                    else map_record.get('suppress_search', False))
    map_control = ('<span class="map-unavailable">위치 미확인</span>'
                   if suppress_map else link(map_url, map_label, 'map-link'))
    if not suppress_map and not catalogue_location and map_record.get("places"):
        map_control = "".join(link(place["url"], place["label"], 'map-link')
                              for place in map_record["places"])
    # Opt in per candidate; use the audited place pin, never the Maps view center.
    esri_view = item.get("esri_view")
    if esri_view and not suppress_map and (place_verified or coordinate_label):
        # A multi-part landmark may use a separate viewing center without
        # changing its audited place pin (e.g. Hajj Terminal east and west).
        latitude, longitude = esri_view.get("center", map_record["coordinate_strings"])
        esri_url = 'https://www.arcgis.com/apps/mapviewer/index.html?' + urlencode({
            'basemapUrl': 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer',
            'center': f'{longitude},{latitude}',
            'level': esri_view['level'],
        })
        map_control += link(esri_url, 'Esri 위성뷰', 'map-link esri-link')
    if shared_model:
        map_control = ''
    area_text = f'사이트 기재 위치 · {item["area"]}' if catalogue_location else item["area"]
    location_detail = (f'<section class="location-record"><h5>위치 기록</h5>'
                       f'<p>{esc(catalogue_location["note"])}</p></section>' if catalogue_location else '')
    coordinate_detail = (render_map_coordinates(map_record)
                         if not (shared_model or catalogue_location or suppress_map) else '')
    image_search_name = item.get("image_search_name") or item["name"]
    city = item["city"]
    image_search_query = (image_search_name if re.search(rf"\b{re.escape(city)}\b", image_search_name, re.IGNORECASE)
                          else f"{city} {image_search_name}")
    image_search_url = 'https://www.google.com/search?' + urlencode({
        'tbm': 'isch', 'q': image_search_query
    })
    state = REVIEW_STATES[item["review_status"]]
    check = item["fact_check"]
    type_label, type_description = LANDMARK_TYPES[item["landmark_type"]]
    search = " ".join(str(item.get(k, "")) for k in (
        "id", "name", "city", "area", "scope_group", "tag", "visual_character", "verification_notes", "selection_suggestion"
    )) + f" {type_label} {type_description}" + {"riyadh":" 리야드", "jeddah":" 제다", "dammam":" 담맘", "khobar":" 코바르"}.get(item["city_key"], "")
    aliases = item.get("name_verification", {}).get("aliases", [])
    if aliases:
        search += " " + " ".join(aliases)
    low = '<span class="badge low" title="정확한 모델링을 위한 자료 부족">DATA LOW</span>' if item["confidence"] == "low" else ""
    status = f'<span class="badge {state}">{esc(item["review_status"])}</span>' if state != "review" else ""
    decision_note = (f'<p class="decision-note"><span>선정 전 확인</span>{esc(item["decision_note"])}</p>'
                     if item.get("decision_note") else "")
    if shared_model:
        decision_note = decision_note.replace('선정 전 확인', '제작 전 확인')
    title_tag = "h3" if item["phase_key"] == "phase-1" else "h4"
    rank = PRIORITIES[item["selection_suggestion"]]
    grade = ('<span class="badge">평가 전</span>' if item.get('_phase2') else
             f'<button type="button" class="badge recommendation priority-{rank}" data-recommendation-reason="{{reason}}" aria-label="추천 등급: {esc(item["selection_suggestion"])}">{esc(item["selection_suggestion"])}</button>')
    assessment = item.get("recommendation_assessment", {})
    tip_reason = assessment.get("reason", "")
    if tip_reason.startswith(("기존 조사에서", "기존 형태 검토", "대상 대응 또는")) or not tip_reason:
        tip_reason = item.get("recommendation_review", {}).get("reason") or check["remaining"]
    grade = grade.replace('{reason}', esc(tip_reason))
    if shared_model:
        grade = ''
    type_badge = f'<span class="type-badge" aria-label="Type: {esc(type_label)}" title="{esc(type_description)}">{esc(type_label)}</span>'
    relationship_tag = (f'<span>{esc(item["tag"])}</span>'
                        if item["city_key"] == "riyadh" and item["phase_key"] == "phase-1" and item.get("tag") else "")
    tag = f'<div class="card-tags">{type_badge}{relationship_tag}</div>'
    sources = "".join(f'<li>{link(url, label)}</li>' for label, url in item["sources"])
    reason = f'<h5>제외 사유</h5><p>{esc(item.get("exclusion_reason", "사용자 제외 결정"))}</p>' if state == "excluded" else ""
    overview = f'<section class="landmark-intro"><h5>랜드마크 소개</h5><p>{esc(item["overview"])}</p></section>'
    if shared_model:
        overview = overview.replace('랜드마크 소개', '모델 소개')
        overview += f'<section class="production-scope"><h5>제작 범위</h5><p>{esc(item["production_scope"])}</p></section>'
    model_scope = item.get("model_scope")
    model_scope_note = (f'<p class="model-scope-note">{esc(model_scope["summary"])}</p>' if model_scope else '')
    if model_scope and model_scope.get("files_url"):
        label, separator, scope = model_scope["summary"].partition(":")
        if separator:
            model_scope_note = (f'<p class="model-scope-note"><a class="model-scope-link" '
                                f'href="{esc(model_scope["files_url"])}">{esc(label)} '
                                f'<span aria-hidden="true">→</span></a> {esc(scope.strip())}</p>')
    model_scope_detail = (f'<section class="model-scope"><h5>기존 모델과의 관계</h5>'
                          f'<p>{esc(model_scope["detail"])}</p></section>' if model_scope else '')
    relations = [("연결 건물", item["connected_building"])] if item.get("connected_building") else []
    relations += [("인접 건물", entry) for entry in item.get("adjacent_buildings", [])]
    relation_links = [f'<button type="button" class="connected-building" data-related-card="{esc(entry["id"])}" aria-haspopup="dialog" aria-controls="research-detail-panel">{kind} · {esc(entry["label"])} <span aria-hidden="true">→</span></button>' for kind, entry in relations]
    related_link = "".join(relation_links)
    relation_notes = "".join(f'<p>{esc(note)}</p>' for note in item.get("relation_notes", []))
    relation_detail = ('<section class="building-relation"><h5>인접·연결 관계</h5>' + "".join(f'<p>{esc(entry["description"])}</p>{control}' for (_, entry), control in zip(relations, relation_links)) + relation_notes + '</section>') if relations or relation_notes else ''
    appearance = f'<h5>외관 특징</h5><p>{esc(item.get("appearance_description", item["visual_character"]))}</p>'
    if check.get('checked_scope') == 'appearance':
        appearance += f'<p class="appearance-evidence">확인 근거: {esc(check["checked"])}</p>'
        checked = ''
    else:
        checked = f'<h5>조사 요약</h5><p>{esc(check["checked"])}</p>'
    if shared_model:
        checked = f'<h5>참고 자료</h5><p>{esc(check["checked"])}</p>'
    external_links = (link(item['reference_url'], '제조사 자료', 'image-search-link') if shared_model
                      else link(image_search_url, 'Google 이미지', 'image-search-link'))
    review_details = (f'            <h5>미확인 사항</h5><p>{esc(check["remaining"])}</p>'
                      f'\n            <h5>검토 메모</h5><p>{esc(item["verification_notes"])}</p>' if not shared_model else '')
    images = item.get("images", [])
    if images:
        photo = images[0]
        thumbnail_transform = (f'transform:scale({esc(photo["thumbnail_scale"])});' if photo.get("thumbnail_scale") else '')
        visual = f'''<button class="photo-open" type="button" aria-label="{esc(item['name'])} 사진과 상세 정보 보기">
          <img src="../images/{esc(photo['file'])}" alt="{esc(photo['alt'])}" width="{photo['width']}" height="{photo['height']}" style="{thumbnail_transform}object-position:{esc(photo.get('thumbnail_position', '50% 50%'))}" loading="lazy" decoding="async"></button>'''
        if photo['kind'] != '외관 사진':
            visual += f'<span class="photo-kind">{esc(photo["kind"])}</span>'
    else:
        visual = f'''<div class="placeholder-art" role="img" aria-label="{esc(item['name'])} 외관 사진 준비 중"><svg aria-hidden="true" viewBox="0 0 80 64"><rect x="9" y="9" width="62" height="46" rx="4"/><circle cx="29" cy="25" r="5"/><path d="m12 48 17-14 12 9 12-18 16 23"/></svg></div>
        <span class="placeholder-caption">외관 사진 준비 중 <small>PHOTO PENDING</small></span>'''
    return f'''<article class="research-card" id="{esc(item['id'])}" data-status="{state}"
      data-kind="{item['kind']}" data-type="{esc(item['landmark_type'])}" data-priority="{rank}" data-search="{esc(search.casefold())}" aria-labelledby="title-{esc(item['id'])}">
      <div class="card-visual{' is-placeholder' if not images else ''}">
        <div class="card-meta"><div class="badges">
          {status}{low}</div></div>
        {visual}
        <button class="comment-thumbnail-badge" type="button" aria-label="코멘트 보기" hidden><span class="comment-update-dot" aria-hidden="true"></span><svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="none"><path d="M13 10.5a1.5 1.5 0 0 1-1.5 1.5H6l-3.5 2V4A1.5 1.5 0 0 1 4 2.5h7.5A1.5 1.5 0 0 1 13 4z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg><span class="comment-thumbnail-count"></span></button>
      </div>
      <div class="card-body"><div class="card-heading"><{title_tag} id="title-{esc(item['id'])}">{esc(item['name'])}</{title_tag}>
        {grade}</div>
        <p class="area">{esc(area_text)}</p>
{related_link}
        {tag}
        <p class="character">{esc(item['visual_character'])}</p>{model_scope_note}
        {decision_note}
        <div class="card-actions"><details><summary>상세 정보 <svg class="chevron" aria-hidden="true" viewBox="0 0 16 16"><path d="m4 6 4 4 4-4"/></svg></summary>
          <div class="detail-body">{overview}{coordinate_detail}{model_scope_detail}{location_detail}{reason}{relation_detail}{appearance}{checked}
{review_details}
            <h5>출처</h5><ul class="sources">{sources}</ul>{render_image_gallery(images)}</div>
        </details><div class="card-external-links">{map_control}{external_links}</div></div>
        <section class="card-comments" aria-label="{esc(item['name'])} 코멘트" hidden>
          <div class="comment-heading"><span class="comment-count" hidden></span>
            <button class="comment-write" type="button" aria-expanded="false" aria-controls="comment-form-{esc(item['id'])}"><svg aria-hidden="true" viewBox="0 0 12 12"><path d="M6 1v10M1 6h10"/></svg>코멘트 남기기</button></div>
          <ul class="comment-list" hidden></ul>
          <div class="comment-list-actions"><button class="comment-expand" type="button" aria-expanded="false" hidden></button><button class="comment-more comment-expand" type="button" hidden>이전 코멘트 더 보기</button></div>
          <form class="comment-composer" id="comment-form-{esc(item['id'])}" hidden>
            <div class="comment-identity" hidden><span>작성자: <span class="comment-identity-name"></span></span><button class="comment-author-change" type="button">변경</button></div>
            <label class="comment-field comment-author-field">작성자<input name="author" autocomplete="name" placeholder="이름" maxlength="40" required></label>
            <label class="comment-field">코멘트<textarea name="comment" placeholder="선정 의견이나 확인할 내용을 남겨주세요." maxlength="1000" aria-describedby="comment-note-{esc(item['id'])}" required></textarea></label>
            <div class="comment-composer-actions"><span class="comment-storage-note" id="comment-note-{esc(item['id'])}">등록한 코멘트는 다른 방문자에게도 표시됩니다.</span>
              <div class="comment-buttons"><button class="comment-cancel" type="button">취소</button><button class="comment-submit" type="submit" disabled>등록</button></div></div>
          </form>
          <p class="comment-feedback" aria-live="polite" hidden></p>
          <button class="comment-retry comment-expand" type="button" hidden>다시 불러오기</button>
        </section>
      </div>
    </article>'''


def build_research(root: Path, output_dir: Path, palette: str, phase=1):
    if phase == 1:
        candidates, date = load_candidates(root)
        cities = CITIES
    else:
        data = json.loads((root / 'research/phase2/candidates.json').read_text(encoding='utf-8'))
        image_file = root / 'research/phase2/images.json'
        phase2_images = json.loads(image_file.read_text(encoding='utf-8'))['candidates'] if image_file.exists() else {}
        candidates, date = data['candidates'] + data.get('common_models', []), data['checked_at']
        cities = (("jeddah", "Jeddah", "건축물 · 조형물"), ("dammam", "Dammam", "건축물 · 조형물"), ("khobar", "Khobar", "건축물 · 조형물"))
        if any(c["city"] == "Riyadh" for c in data["candidates"]):
            cities = (("riyadh", "Riyadh", "건축물 · 조형물"),) + cities
        if data.get('common_models'):
            cities += (("common", "공통 배치용 모델", "여러 장소에 반복 배치 · 설치 위치 미지정"),)
        for c in candidates:
            c.update(city_key='common' if c.get('shared_model') else c['city'].lower().replace('al ', ''), phase_key='phase-1', tag='', _phase2=True,
                     kind='shared-model' if c.get('shared_model') else 'sculpture' if c['landmark_type']=='sculpture' else 'building',
                     review_status='검토 중', selection_suggestion='검토', confidence='partial', images=phase2_images.get(c['id'], []),
                     map_record=c.get('map_record', {'status':'unresolved', 'suppress_search': c.get('suppress_map', False)}),
                     verification_notes=c['remaining'], decision_note=c['remaining'],
                     fact_check={'date':date,'checked':c['evidence'],'remaining':c['remaining']},
                     sources=[(source_label(s['url']), s['url']) for s in c['sources']])
        existing, _ = load_candidates(root)
        ids = {c['id'] for c in candidates}
        if len(ids) != len(candidates) or ids.intersection(c['id'] for c in existing):
            raise ValueError('Duplicate Phase 2 IDs')
    counts = {key: sum(REVIEW_STATES[c["review_status"]] == key for c in candidates) for key in REVIEW_STATES.values()}
    order_help = (
        '카드는 도시별로 조사 번호가 작은 순서대로 표시합니다. Phase 2 후보는 추천 등급 평가 전입니다.'
        if phase == 2 else
        '카드는 추천 → 검토 → 보류 순으로 표시하며, 추천 등급은 기존 조건·모델링 리소스·캐릭터성을 함께 평가한 의견입니다. 추천은 우선 후보, 검토는 조건이나 자료 보완이 필요한 후보, 보류는 판단 근거가 부족한 후보입니다. 최종 선정과는 구분합니다.'
    )
    overview, sections = [], []
    for city_key, city, description in cities:
        section_id = city_key
        items = [c for c in candidates if c["city_key"] == city_key]
        if phase == 2:
            items.sort(key=lambda c: (c["id"][0], int(c["id"][1:])))
        type_stats = "".join(
            f'<div class="stat"><span class="stat-label">{label}</span><span class="stat-num" data-count-for="{section_id}" data-count-kind="{kind}">{sum(c["kind"] == kind for c in items)}</span></div>'
            for kind, label in ((("shared-model", "모델"),) if city_key == "common" else (("building", "건축물"), ("sculpture", "조형물")))
            if city_key != "riyadh" or kind == "building" or any(c["kind"] == kind for c in items)
        )
        overview.append(f'<div class="city-overview"><a class="jump-link city-jump" href="#{section_id}">{city}</a><div class="hero-stats">{type_stats}</div></div>')
        core = [c for c in items if c["phase_key"] == "phase-1"]
        designated = [c for c in items if c["phase_key"] == "designated"]
        extended = [c for c in items if c["phase_key"] == "extended"]
        cards = "\n".join(render_card(c) for c in core)
        designated_section = ""
        if designated:
            designated_cards = "\n".join(render_card(c) for c in designated)
            designated_section = f'''<section class="scope-section" id="designated" aria-labelledby="heading-designated">
              <header class="scope-head"><h3 id="heading-designated">별도 지정 <span class="scope-count">{len(designated)}</span></h3><span>King Fahd Road 주변 목록과 별도로 지정한 Phase 1 대상</span></header>
              <div class="cards-grid">{designated_cards}</div></section>'''
        extended_section = ""
        if extended:
            extended_cards = "\n".join(render_card(c) for c in extended)
            extended_section = f'''<section class="scope-section" id="extended" aria-labelledby="heading-extended">
              <header class="scope-head"><h3 id="heading-extended">권역 확장 <span class="scope-count">{len(extended)}</span></h3><span>구도심·Al Nakheel 등 Riyadh 내 다른 지역까지 조사 범위 확대</span></header>
              <div class="cards-grid">{extended_cards}</div></section>'''
        empty = " hidden" if items else ""
        sections.append(f'''<section class="city-section" id="{section_id}" aria-labelledby="heading-{section_id}">
          <header class="section-head"><div class="section-title"><h2 id="heading-{section_id}">{city}<span class="section-count" aria-live="polite">{len(items)}</span></h2><p>{description}</p></div>
            <div class="section-controls"><button class="comment-filter" type="button" aria-label="{city} 코멘트 있는 카드만 보기" aria-pressed="false" title="{city} 코멘트 있는 카드만 보기" disabled><span class="comment-update-dot" aria-hidden="true"></span><svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="none"><path d="M13 10.5a1.5 1.5 0 0 1-1.5 1.5H6l-3.5 2V4A1.5 1.5 0 0 1 4 2.5h7.5A1.5 1.5 0 0 1 13 4z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg><span class="comment-filter-label"><span>코멘트</span><span class="comment-filter-count" aria-hidden="true">—</span></span></button>
            <div class="display-help"><button type="button" class="help-trigger" aria-label="{city} 표시 기준" aria-describedby="help-{section_id}"><svg aria-hidden="true" viewBox="0 0 20 20"><circle cx="10" cy="10" r="7.5"/><path d="M10 9v5"/><circle class="info-dot" cx="10" cy="6" r=".8"/></svg></button>
              <p class="help-tooltip" id="help-{section_id}" role="tooltip" hidden>사진의 출처·시점은 상세 정보에서 확인할 수 있습니다. 미확보 이미지는 준비 중으로 표시합니다. 건수는 검색어와 해당 도시의 코멘트 필터를 반영합니다. 코멘트 옆 숫자는 검색 조건에 맞는 코멘트가 있는 카드 수이며, 코멘트 총 개수와는 다릅니다. {order_help}</p>
            </div></div></header>
          <p class="comment-filter-feedback" role="status" hidden></p><span class="comment-filter-status visually-hidden" role="status"></span>
          <div class="cards-grid">{cards}</div>{designated_section}{extended_section}<p class="section-empty" aria-live="polite"{empty}>아직 등록된 조사 항목이 없습니다.</p></section>''')
    config_path = root / "data/firebase.json"
    firebase_config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    replacements = {
        "{{COMMENT_STORE_VERSION}}": hashlib.sha256((root / "assets/research-comment-store.js").read_bytes()).hexdigest()[:12],
        "{{COMMENT_READ_VERSION}}": hashlib.sha256((root / "assets/research-comment-read-state.js").read_bytes()).hexdigest()[:12],
        "{{FIREBASE_CONFIG}}": json.dumps(firebase_config, ensure_ascii=False).replace("<", "\\u003c"),
        "{{PALETTE}}": palette, "{{TOTAL}}": str(len(candidates)),
        "{{REVIEW_COUNT}}": str(counts["review"]), "{{SELECTED_COUNT}}": str(counts["selected"]),
        "{{EXCLUDED_COUNT}}": str(counts["excluded"]), "{{CHECK_DATE}}": esc(date),
        "{{OVERVIEW}}": "\n".join(overview), "{{SECTIONS}}": "\n".join(sections),
    }
    page = (root / "templates/research.html.tpl").read_text(encoding="utf-8")
    phase_nav = ('<nav class="phase-nav" aria-label="조사 단계"><a href="./"' + (' aria-current="page"' if phase == 1 else '') + '>Phase 1</a><a href="./phase2.html"' + (' aria-current="page"' if phase == 2 else '') + '>Phase 2</a></nav>')
    page = page.replace('{{PHASE_NAV}}', phase_nav)
    page = page.replace('{{PHASE_NUMBER}}', str(phase))
    if phase == 2:
        page = page.replace('신규 랜드마크 후보의 외형 특징과 조사 자료를 지역별로 모았습니다.', 'Phase 2 선정 후보입니다. 위치와 외관 자료는 추가 확인이 필요합니다.')
    for token, value in replacements.items():
        page = page.replace(token, value)
    target = output_dir / ("research/index.html" if phase == 1 else "research/phase2.html")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page, encoding="utf-8")
    assets_dir = output_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "assets/research-comment-store.js", assets_dir / "research-comment-store.js")
    shutil.copyfile(root / "assets/research-comment-read-state.js", assets_dir / "research-comment-read-state.js")
    print(f"✓ {target.relative_to(root)} ({len(candidates)} research cards)")
