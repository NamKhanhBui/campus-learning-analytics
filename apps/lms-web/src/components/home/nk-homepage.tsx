"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Menu,
  PlayCircle,
  ShieldCheck,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { NkBrandLogo } from "@/components/layout/nk-brand";
import {
  EXAM_ROADMAP_STAGES,
  GRADE_TRACKS,
  type GradeKey,
  QD764_STRUCTURE_ROWS,
  SUBJECTS_BY_GRADE,
} from "@/components/home/home-data";
import "@/components/home/home.css";

type SpecimenTab = "video" | "practice" | "exam";

const SPECIMEN_TABS: { id: SpecimenTab; label: string }[] = [
  { id: "video", label: "Học qua Video" },
  { id: "practice", label: "Luyện tập 4 mức độ" },
  { id: "exam", label: "Phòng thi chuẩn 2025" },
];

const NAV_SECTIONS = [
  { id: "chon-mon", href: "#chon-mon", label: "Môn học THPT" },
  { id: "lo-trinh", href: "#lo-trinh", label: "Lộ trình ôn thi" },
  { id: "cau-truc-2025", href: "#cau-truc-2025", label: "Cấu trúc đề 2025" },
] as const;

export function NkHomepage() {
  const { user, loading } = useAuth();
  const [selectedGrade, setSelectedGrade] = useState<GradeKey>("12");
  const [specimenTab, setSpecimenTab] = useState<SpecimenTab>("video");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [activeSection, setActiveSection] = useState<string>("");
  const specimenInteracted = useRef(false);
  const gradeInteracted = useRef(false);

  const isInstructor = Boolean(user?.roles.includes("instructor") || user?.roles.includes("admin"));
  const workspaceHref = isInstructor ? "/instructor/curriculum" : "/student/courses";
  const workspaceLabel = isInstructor ? "Vào Cổng Giáo viên" : "Vào Góc học tập";

  useEffect(() => {
    function handleScroll() {
      setScrolled(window.scrollY > 8);
    }
    handleScroll();
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return undefined;
    const elements = NAV_SECTIONS.map((s) => document.getElementById(s.id)).filter(
      (el): el is HTMLElement => Boolean(el)
    );
    if (elements.length === 0) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.find((e) => e.isIntersecting);
        if (visible?.target?.id) {
          setActiveSection(visible.target.id);
        }
      },
      { rootMargin: "-20% 0px -60% 0px", threshold: 0.05 }
    );
    elements.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileMenuOpen(false);
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileMenuOpen]);

  function resolveStudentRoute(targetPath: string): string {
    if (!user) return "/login";
    if (isInstructor) {
      if (targetPath === "/student/mock-exams") return "/instructor/exams";
      if (targetPath === "/student/practice") return "/instructor/grades";
      return "/instructor/curriculum";
    }
    return targetPath;
  }

  function handleSelectGrade(grade: GradeKey) {
    gradeInteracted.current = true;
    setSelectedGrade(grade);
  }

  function handleSelectSpecimen(tab: SpecimenTab) {
    specimenInteracted.current = true;
    setSpecimenTab(tab);
  }

  function handleGradeKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      handleSelectGrade(GRADE_TRACKS[(idx + 1) % GRADE_TRACKS.length].grade);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      handleSelectGrade(GRADE_TRACKS[(idx - 1 + GRADE_TRACKS.length) % GRADE_TRACKS.length].grade);
    }
  }

  function handleSpecimenKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      handleSelectSpecimen(SPECIMEN_TABS[(idx + 1) % SPECIMEN_TABS.length].id);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      handleSelectSpecimen(SPECIMEN_TABS[(idx - 1 + SPECIMEN_TABS.length) % SPECIMEN_TABS.length].id);
    }
  }

  const currentTrack = GRADE_TRACKS.find((g) => g.grade === selectedGrade) ?? GRADE_TRACKS[2];
  const subjects = SUBJECTS_BY_GRADE[selectedGrade];

  return (
    <div className="hm-page">
      {/* Top Edge-Aligned Single-Line Navigation */}
      <header className="hm-nav" data-scrolled={scrolled ? "true" : "false"}>
        <div className="hm-container hm-nav-inner">
          <Link href="/" className="shrink-0 rounded-md" aria-label="Trang chủ NK LEARNING">
            <NkBrandLogo compact />
          </Link>

          <nav aria-label="Điều hướng trang chủ" className="hm-nav-links">
            {NAV_SECTIONS.map((item) => (
              <a
                key={item.id}
                href={item.href}
                aria-current={activeSection === item.id ? "true" : undefined}
                className="hm-nav-link"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hm-nav-actions">
            {!loading && user ? (
              <Link href={workspaceHref} className="hm-btn-primary">
                <span>{workspaceLabel}</span>
                <ArrowRight className="hm-btn-icon-shift h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
              </Link>
            ) : (
              <>
                <Link href="/login" className="hm-btn-outline">
                  Đăng nhập
                </Link>
                <a href="#chon-mon" className="hm-btn-primary hm-nav-secondary-cta">
                  Chọn môn học
                </a>
              </>
            )}

            <button
              type="button"
              aria-label="Mở menu trang chủ"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen(true)}
              className="hm-nav-menu-btn"
            >
              <Menu className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Navigation Drawer */}
      {mobileMenuOpen ? (
        <div
          className="hm-drawer-root"
          role="dialog"
          aria-modal="true"
          aria-label="Điều hướng trang chủ"
        >
          <div className="hm-drawer-backdrop" onClick={() => setMobileMenuOpen(false)} />
          <div className="hm-drawer-panel">
            <div className="hm-drawer-head">
              <NkBrandLogo compact />
              <button
                type="button"
                aria-label="Đóng menu trang chủ"
                onClick={() => setMobileMenuOpen(false)}
                className="hm-nav-menu-btn"
              >
                <X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>

            <nav className="hm-drawer-nav" aria-label="Liên kết mục trang chủ">
              {NAV_SECTIONS.map((item) => (
                <a
                  key={item.id}
                  href={item.href}
                  aria-current={activeSection === item.id ? "true" : undefined}
                  onClick={() => setMobileMenuOpen(false)}
                  className="hm-drawer-link"
                >
                  <span>{item.label}</span>
                  <ArrowRight className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                </a>
              ))}
            </nav>

            <div className="hm-drawer-foot">
              {!loading && user ? (
                <Link
                  href={workspaceHref}
                  onClick={() => setMobileMenuOpen(false)}
                  className="hm-btn-primary"
                >
                  <span>{workspaceLabel}</span>
                  <ArrowRight className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                </Link>
              ) : (
                <>
                  <Link
                    href="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    className="hm-btn-outline"
                  >
                    Đăng nhập hoặc Đăng ký
                  </Link>
                  <a
                    href="#chon-mon"
                    onClick={() => setMobileMenuOpen(false)}
                    className="hm-btn-primary"
                  >
                    Chọn môn học ngay
                  </a>
                </>
              )}
            </div>
          </div>
        </div>
      ) : null}

      <main>
        {/* Hero Stage (Fits cleanly within 1280 x 800) */}
        <section className="hm-hero" aria-labelledby="hero-heading">
          <div className="hm-container hm-hero-grid">
            <div className="hm-hero-copy">
              <h1 id="hero-heading" className="hm-hero-title hm-stagger-1">
                Học chắc nền tảng, thi chuẩn 2025
              </h1>
              <p className="hm-hero-lead hm-stagger-2">
                Bài giảng video tương tác theo giây, luyện tập bốn mức độ và thi thử THPT Quốc gia cho Khối 10, 11 và 12.
              </p>
              <div className="hm-hero-actions hm-stagger-3">
                <a href="#chon-mon" className="hm-btn-primary">
                  <span>Chọn môn học ngay</span>
                  <ArrowRight className="hm-btn-icon-shift h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                </a>
                <a href="#lo-trinh" className="hm-link-underline">
                  Xem lộ trình ôn thi
                </a>
              </div>
            </div>

            {/* Real Product Workflow Specimen */}
            <div className="hm-specimen hm-stagger-4" data-slot="hero" data-kind="product">
              <div className="hm-specimen-tabs" role="tablist" aria-label="Mô phỏng ba chế độ học">
                {SPECIMEN_TABS.map((tab, idx) => {
                  const selected = specimenTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      id={`specimen-tab-${tab.id}`}
                      aria-selected={selected}
                      aria-controls={`specimen-panel-${tab.id}`}
                      tabIndex={selected ? 0 : -1}
                      onClick={() => handleSelectSpecimen(tab.id)}
                      onKeyDown={(e) => handleSpecimenKeyDown(e, idx)}
                      className="hm-specimen-tab"
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {specimenTab === "video" ? (
                <div
                  key="video"
                  id="specimen-panel-video"
                  aria-labelledby="specimen-tab-video"
                  className={specimenInteracted.current ? "hm-specimen-body hm-panel-animate" : "hm-specimen-body"}
                  role="tabpanel"
                >
                  <div className="hm-specimen-head">
                    <span className="hm-specimen-title">Toán 12 — Bài giảng Cực trị hàm số</span>
                    <span className="hm-specimen-meta">Mốc tương tác 00:15</span>
                  </div>
                  <div className="hm-specimen-rows">
                    <div className="hm-specimen-row">
                      <span>Kiểm tra khái niệm ngay trong video trước khi phát tiếp</span>
                      <span className="hm-badge-soft">Tương tác bắt buộc</span>
                    </div>
                    <div className="hm-specimen-row">
                      <span>Đồ thị hàm bậc ba y = x^3 - 3x + 2 đạt cực đại tại</span>
                      <span className="font-mono-num font-bold">x = -1</span>
                    </div>
                    <div className="hm-specimen-row">
                      <span>Trạng thái mở khóa phân đoạn bài giảng tiếp theo</span>
                      <span className="hm-badge-success">Hoàn thành mốc</span>
                    </div>
                  </div>
                </div>
              ) : specimenTab === "practice" ? (
                <div
                  key="practice"
                  id="specimen-panel-practice"
                  aria-labelledby="specimen-tab-practice"
                  className={specimenInteracted.current ? "hm-specimen-body hm-panel-animate" : "hm-specimen-body"}
                  role="tabpanel"
                >
                  <div className="hm-specimen-head">
                    <span className="hm-specimen-title">Luyện tập theo Chương &amp; Bài học</span>
                    <span className="hm-specimen-meta">Chấm điểm tức thì từng câu</span>
                  </div>
                  <div className="hm-specimen-rows">
                    <div className="hm-specimen-row">
                      <span>Phân cấp câu hỏi: Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao</span>
                      <span className="hm-badge-soft">4 mức độ</span>
                    </div>
                    <div className="hm-specimen-row">
                      <span>Chọn đáp án xong hiển thị ngay đáp án đúng và lời giải chi tiết</span>
                      <span className="hm-badge-success">Xem giải thích ngay</span>
                    </div>
                    <div className="hm-specimen-row">
                      <span>Tự động tổng hợp câu làm sai để ôn tập lại theo chuyên đề</span>
                      <span className="font-mono-num">Thang điểm 10,00</span>
                    </div>
                  </div>
                </div>
              ) : (
                <div
                  key="exam"
                  id="specimen-panel-exam"
                  aria-labelledby="specimen-tab-exam"
                  className={specimenInteracted.current ? "hm-specimen-body hm-panel-animate" : "hm-specimen-body"}
                  role="tabpanel"
                >
                  <div className="hm-specimen-head">
                    <span className="hm-specimen-title">Kỳ thi thử THPT Quốc gia 2025</span>
                    <span className="hm-specimen-meta">QĐ 764/QĐ-BGDĐT</span>
                  </div>
                  <div className="hm-specimen-rows">
                    <div className="hm-specimen-row">
                      <span>Phần I (12 câu 4 lựa chọn), Phần II (4 câu Đúng Sai), Phần III (6 câu)</span>
                      <span className="font-mono-num font-bold">90 phút</span>
                    </div>
                    <div className="hm-specimen-row">
                      <span>Chấm lũy tiến Phần II: 0,10 / 0,25 / 0,50 / 1,00 điểm</span>
                      <span className="hm-badge-soft">Tự động chấm điểm</span>
                    </div>
                    <div className="hm-specimen-row">
                      <span>Đồng bộ điểm ngay về Bảng điểm Giáo viên sau khi xác nhận nộp</span>
                      <span className="hm-badge-success">Giám sát phòng thi</span>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Section 1: Interactive Subject Directory by Grade */}
        <section id="chon-mon" className="hm-section" aria-labelledby="subjects-heading">
          <div className="hm-container">
            <div className="hm-section-head">
              <h2 id="subjects-heading" className="hm-h2">
                Chọn khối lớp và môn học
              </h2>
              <p className="hm-section-lead">
                Nội dung bám sát chương trình GDPT 2018 của ba bộ sách Kết nối tri thức, Chân trời sáng tạo và Cánh Diều.
              </p>
            </div>

            <div className="hm-grade-bar">
              <div className="hm-segmented" role="tablist" aria-label="Chọn khối lớp THPT">
                {GRADE_TRACKS.map((track, idx) => {
                  const selected = track.grade === selectedGrade;
                  return (
                    <button
                      key={track.grade}
                      type="button"
                      role="tab"
                      id={`grade-tab-${track.grade}`}
                      aria-selected={selected}
                      aria-controls={`grade-panel-${track.grade}`}
                      tabIndex={selected ? 0 : -1}
                      onClick={() => handleSelectGrade(track.grade)}
                      onKeyDown={(e) => handleGradeKeyDown(e, idx)}
                      className="hm-seg-btn"
                    >
                      {track.label}
                    </button>
                  );
                })}
              </div>

              <div className="text-sm hm-text-muted">
                <span className="font-bold hm-text-ink">{currentTrack.headline}</span>
                <span className="ml-3 font-mono-num text-xs hm-text-subtle">
                  {subjects.length} môn học
                </span>
              </div>
            </div>

            <div
              key={selectedGrade}
              id={`grade-panel-${selectedGrade}`}
              role="tabpanel"
              aria-labelledby={`grade-tab-${selectedGrade}`}
              className={gradeInteracted.current ? "hm-subject-grid hm-panel-animate" : "hm-subject-grid"}
            >
              {subjects.map((subj) => (
                <article key={subj.courseId} className="hm-subject-cell">
                  <div>
                    <div className="hm-subject-title-row">
                      <h3 className="hm-subject-name">{subj.name}</h3>
                      <span className="hm-subject-code">{subj.courseId}</span>
                    </div>
                    <p className="hm-subject-desc">{subj.shortDesc}</p>
                  </div>

                  <div className="space-y-3">
                    <div className="hm-subject-meta">
                      {subj.textbooks.map((tb) => (
                        <span key={tb} className="hm-badge-soft">
                          {tb}
                        </span>
                      ))}
                      <span className="hm-badge-success">{subj.examFocus}</span>
                    </div>

                    <div className="hm-subject-links">
                      <Link href={resolveStudentRoute("/student/courses")} className="hm-subject-action">
                        <PlayCircle className="h-3.5 w-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                        <span>Học video</span>
                      </Link>
                      <Link href={resolveStudentRoute("/student/practice")} className="hm-subject-action">
                        <ClipboardList className="h-3.5 w-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                        <span>Luyện tập</span>
                      </Link>
                      <Link href={resolveStudentRoute("/student/mock-exams")} className="hm-subject-action">
                        <ShieldCheck className="h-3.5 w-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                        <span>Luyện thi</span>
                      </Link>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Section 2: Narrative 3-Stage Exam Prep Roadmap */}
        <section id="lo-trinh" className="hm-section-tinted" aria-labelledby="roadmap-heading">
          <div className="hm-container">
            <div className="hm-section-head">
              <h2 id="roadmap-heading" className="hm-h2">
                Lộ trình ôn thi ba chặng
              </h2>
              <p className="hm-section-lead">
                Quy trình học tập tách bạch ba bước từ tiếp thu bài giảng đến rèn kỹ năng và kiểm chứng điểm số thật cho {currentTrack.label}.
              </p>
            </div>

            <ol className="hm-roadmap-list">
              {EXAM_ROADMAP_STAGES.map((stage) => (
                <li key={stage.stageNumber} className="hm-roadmap-item">
                  <div>
                    <h3 className="hm-stage-title">{stage.title}</h3>
                    <p className="hm-stage-focus">
                      Trọng tâm {currentTrack.label}: {stage.gradeFocus[selectedGrade]}
                    </p>
                  </div>

                  <div>
                    <p className="hm-stage-body">{stage.description}</p>
                    <div className="hm-stage-footer">
                      <span className="inline-flex items-center gap-1.5 text-sm font-medium hm-text-success">
                        <CheckCircle2 className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                        <span>{stage.outcome}</span>
                      </span>
                      <Link href={resolveStudentRoute(stage.routeHref)} className="hm-btn-outline">
                        <span>{user ? stage.routeLabel : "Đăng nhập để mở"}</span>
                        <ArrowRight className="hm-btn-icon-shift h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                      </Link>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Section 3: QĐ 764/QĐ-BGDĐT 2025 Exam Format Table */}
        <section id="cau-truc-2025" className="hm-section" aria-labelledby="spec-heading">
          <div className="hm-container">
            <div className="hm-section-head">
              <h2 id="spec-heading" className="hm-h2">
                Cấu trúc đề thi chuẩn 2025
              </h2>
              <p className="hm-section-lead">
                Áp dụng quy tắc chấm điểm theo Quyết định 764/QĐ-BGDĐT cho các kỳ thi thử Khối 12 và kiểm tra định kỳ Khối 10, 11.
              </p>
            </div>

            <div className="hm-table-wrap">
              <table className="hm-table">
                <thead>
                  <tr>
                    <th scope="col">Cấu phần đề thi</th>
                    <th scope="col">Hình thức câu hỏi</th>
                    <th scope="col">Quy tắc chấm điểm</th>
                    <th scope="col">Phạm vi áp dụng</th>
                  </tr>
                </thead>
                <tbody>
                  {QD764_STRUCTURE_ROWS.map((row) => (
                    <tr key={row.part}>
                      <td className="font-bold">{row.part}</td>
                      <td>{row.format}</td>
                      <td className="font-mono-num font-bold hm-text-accent">{row.scoringRule}</td>
                      <td className="text-sm hm-text-muted">{row.notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* Closing Action Band */}
        <section className="hm-band" aria-labelledby="cta-heading">
          <div className="hm-container hm-band-inner">
            <div>
              <h2 id="cta-heading" className="hm-band-title">
                {user ? "Tiếp tục phiên học tập của bạn" : "Bắt đầu ôn luyện cùng NK LEARNING"}
              </h2>
              <p className="hm-band-desc">
                {user
                  ? "Mở ngay khu vực học video, luyện tập bốn mức độ hoặc phòng thi thử THPT."
                  : "Đăng nhập tài khoản nhà trường hoặc tự đăng ký tài khoản học sinh Khối 10, 11, 12 chỉ trong một phút."}
              </p>
            </div>
            <Link href={user ? workspaceHref : "/login"} className="hm-btn-on-accent">
              <BookOpen className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
              <span>{user ? workspaceLabel : "Đăng nhập hoặc Đăng ký"}</span>
            </Link>
          </div>
        </section>
      </main>

      {/* Clean Mast Footer */}
      <footer className="hm-footer">
        <div className="hm-container">
          <div className="hm-footer-grid">
            <div className="space-y-3">
              <NkBrandLogo compact />
              <p className="max-w-sm leading-relaxed hm-text-subtle">
                Nền tảng học tập và luyện thi trực tuyến dành cho học sinh THPT Khối 10, 11 và 12 theo chương trình GDPT 2018.
              </p>
            </div>

            <div className="space-y-2">
              <p className="hm-footer-heading">Điều hướng nhanh</p>
              <ul className="space-y-1.5">
                <li>
                  <a href="#chon-mon" className="hm-footer-link">
                    Danh mục môn học THPT
                  </a>
                </li>
                <li>
                  <a href="#lo-trinh" className="hm-footer-link">
                    Lộ trình ôn thi 3 chặng
                  </a>
                </li>
                <li>
                  <a href="#cau-truc-2025" className="hm-footer-link">
                    Cấu trúc đề thi QĐ 764
                  </a>
                </li>
                <li>
                  <Link href="/login" className="hm-footer-link">
                    Đăng nhập và Đăng ký tài khoản
                  </Link>
                </li>
              </ul>
            </div>

            <div className="space-y-2">
              <p className="hm-footer-heading">Thông tin hệ thống</p>
              <dl className="space-y-1.5">
                <div className="hm-dl-row">
                  <dt className="hm-text-subtle">Chương trình:</dt>
                  <dd className="font-mono-num hm-text-ink">GDPT 2018</dd>
                </div>
                <div className="hm-dl-row">
                  <dt className="hm-text-subtle">Chuẩn đề thi:</dt>
                  <dd className="font-mono-num hm-text-ink">QĐ 764/QĐ-BGDĐT</dd>
                </div>
                <div className="hm-dl-row">
                  <dt className="hm-text-subtle">Hỗ trợ học vụ:</dt>
                  <dd className="font-mono-num hm-text-ink">hotro@nklearning.edu.vn</dd>
                </div>
              </dl>
            </div>
          </div>

          <div className="hm-footer-bottom">
            <span>© 2026 NK LEARNING — Nền tảng Học trực tuyến THPT</span>
            <span>Ba bộ sách Kết nối tri thức, Chân trời sáng tạo và Cánh Diều</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
