export type GradeKey = "10" | "11" | "12";

export interface SubjectCatalogueItem {
  courseId: string;
  name: string;
  shortDesc: string;
  department: string;
  textbooks: string[];
  examFocus: string;
}

export interface GradeTrackInfo {
  grade: GradeKey;
  label: string;
  headline: string;
  summary: string;
  targetExam: string;
}

export interface RoadmapStageItem {
  stageNumber: string;
  title: string;
  description: string;
  outcome: string;
  routeHref: string;
  routeLabel: string;
  gradeFocus: Record<GradeKey, string>;
}

export interface ExamStructureRow {
  part: string;
  format: string;
  scoringRule: string;
  notes: string;
}

export const GRADE_TRACKS: GradeTrackInfo[] = [
  {
    grade: "10",
    label: "Khối 10",
    headline: "Xây nền tảng chương trình GDPT 2018",
    summary: "Làm quen phương pháp học qua video tương tác, rèn phản xạ bốn mức độ và kiểm tra định kỳ.",
    targetExam: "Giữa kỳ & Cuối kỳ",
  },
  {
    grade: "11",
    label: "Khối 11",
    headline: "Hệ thống chuyên đề trọng tâm & vận dụng",
    summary: "Kết nối kiến thức cốt lõi 7 môn học, luyện giải nhanh từng chương và chuẩn bị bước đệm lớp 12.",
    targetExam: "Giữa kỳ & Học kỳ",
  },
  {
    grade: "12",
    label: "Khối 12",
    headline: "Tổng ôn & thi thử THPT Quốc gia 2025",
    summary: "Luyện tập chuyên sâu và làm đề thi thử 3 phần chuẩn Quyết định 764 của Bộ GD&ĐT.",
    targetExam: "THPT Quốc gia 2025",
  },
];

export const SUBJECTS_BY_GRADE: Record<GradeKey, SubjectCatalogueItem[]> = {
  "10": [
    {
      courseId: "TOAN10",
      name: "Toán 10",
      shortDesc: "Mệnh đề, tập hợp, hàm số bậc hai và hình học tọa độ",
      department: "Tổ Toán - Tin",
      textbooks: ["Kết nối tri thức", "Chân trời sáng tạo"],
      examFocus: "Đề Giữa kỳ & Cuối kỳ",
    },
    {
      courseId: "VAN10",
      name: "Ngữ văn 10",
      shortDesc: "Đọc hiểu văn bản dân gian, trung đại và nghị luận xã hội",
      department: "Tổ Ngữ văn",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Đề Đọc hiểu & Nghị luận",
    },
    {
      courseId: "ANH10",
      name: "Tiếng Anh 10",
      shortDesc: "Ngữ pháp nền tảng, đọc hiểu chủ đề và từ vựng học thuật",
      department: "Tổ Ngoại ngữ",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Đề Giữa kỳ & Cuối kỳ",
    },
    {
      courseId: "SU10",
      name: "Lịch sử 10",
      shortDesc: "Sử học, văn minh thế giới và Việt Nam cổ trung đại",
      department: "Tổ Khoa học Xã hội",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Trắc nghiệm & Đúng Sai 4 ý",
    },
  ],
  "11": [
    {
      courseId: "TOAN11",
      name: "Toán 11",
      shortDesc: "Lượng giác, dãy số, giới hạn, đạo hàm và quan hệ vuông góc",
      department: "Tổ Toán - Tin",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Đề Giữa kỳ & Học kỳ",
    },
    {
      courseId: "VAN11",
      name: "Ngữ văn 11",
      shortDesc: "Văn học hiện đại, thơ trữ tình và nghị luận xã hội",
      department: "Tổ Ngữ văn",
      textbooks: ["Chân trời sáng tạo"],
      examFocus: "Đọc hiểu & Viết văn bản",
    },
    {
      courseId: "ANH11",
      name: "Tiếng Anh 11",
      shortDesc: "Cấu trúc câu nâng cao và luyện kỹ năng đọc điền khuyết",
      department: "Tổ Ngoại ngữ",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Đề Giữa kỳ & Học kỳ",
    },
    {
      courseId: "SU11",
      name: "Lịch sử 11",
      shortDesc: "Cách mạng cận đại, ASEAN và lịch sử bảo vệ Tổ quốc",
      department: "Tổ Khoa học Xã hội",
      textbooks: ["Cánh Diều"],
      examFocus: "Trắc nghiệm & Đúng Sai 4 ý",
    },
    {
      courseId: "LY11",
      name: "Vật lý 11",
      shortDesc: "Dao động điều hòa, sóng cơ, điện trường và dòng điện",
      department: "Tổ Khoa học Tự nhiên",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Trắc nghiệm 3 phần chuẩn mới",
    },
    {
      courseId: "HOA11",
      name: "Hóa học 11",
      shortDesc: "Cân bằng hóa học, hợp chất nitơ, lưu huỳnh và hữu cơ",
      department: "Tổ Khoa học Tự nhiên",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Luyện tập bài toán & lý thuyết",
    },
    {
      courseId: "TIN11",
      name: "Tin học 11",
      shortDesc: "Cơ sở dữ liệu quan hệ, SQL và giải thuật cơ bản",
      department: "Tổ Toán - Tin",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Định hướng CS & Ứng dụng",
    },
    {
      courseId: "GDKTPL11",
      name: "GD Kinh tế & Pháp luật 11",
      shortDesc: "Cạnh tranh, cung cầu, lạm phát và quyền bình đẳng",
      department: "Tổ Khoa học Xã hội",
      textbooks: ["Cánh Diều"],
      examFocus: "Tình huống & Đúng Sai 4 ý",
    },
  ],
  "12": [
    {
      courseId: "TOAN12",
      name: "Toán 12",
      shortDesc: "Khảo sát hàm số, nguyên hàm tích phân và hình học Oxyz",
      department: "Tổ Toán - Tin",
      textbooks: ["Kết nối tri thức", "Cánh Diều"],
      examFocus: "THPT QG 2025 (22 câu)",
    },
    {
      courseId: "VAN12",
      name: "Ngữ văn 12",
      shortDesc: "Văn học hiện đại, đọc hiểu và viết đoạn nghị luận chuẩn 2025",
      department: "Tổ Ngữ văn",
      textbooks: ["Kết nối tri thức", "Cánh Diều"],
      examFocus: "Đề minh họa 2025",
    },
    {
      courseId: "ANH12",
      name: "Tiếng Anh 12",
      shortDesc: "Đọc hiểu học thuật, sắp xếp hội thoại và hoàn thành văn bản",
      department: "Tổ Ngoại ngữ",
      textbooks: ["Kết nối tri thức", "Chân trời sáng tạo"],
      examFocus: "THPT QG 2025 (40 câu)",
    },
    {
      courseId: "LY12",
      name: "Vật lý 12",
      shortDesc: "Vật lý nhiệt, khí lý tưởng, từ trường và vật lý hạt nhân",
      department: "Tổ Khoa học Tự nhiên",
      textbooks: ["Kết nối tri thức", "Chân trời sáng tạo"],
      examFocus: "THPT QG 2025 (28 câu)",
    },
    {
      courseId: "HOA12",
      name: "Hóa học 12",
      shortDesc: "Ester, lipid, carbohydrate, điện phân và phức chất",
      department: "Tổ Khoa học Tự nhiên",
      textbooks: ["Cánh Diều"],
      examFocus: "THPT QG 2025 (28 câu)",
    },
    {
      courseId: "SINH12",
      name: "Sinh học 12",
      shortDesc: "Di truyền phân tử, quy luật di truyền, tiến hóa và sinh thái",
      department: "Tổ Khoa học Tự nhiên",
      textbooks: ["Kết nối tri thức"],
      examFocus: "THPT QG 2025 (28 câu)",
    },
    {
      courseId: "SU12",
      name: "Lịch sử 12",
      shortDesc: "Thế giới sau 1945, ASEAN và lịch sử Việt Nam hiện đại",
      department: "Tổ Khoa học Xã hội",
      textbooks: ["Kết nối tri thức"],
      examFocus: "THPT QG 2025 (28 câu)",
    },
    {
      courseId: "TIN12",
      name: "Tin học 12",
      shortDesc: "Mạng máy tính, AI, HTML/CSS và phân nhánh CS hoặc Ứng dụng",
      department: "Tổ Toán - Tin",
      textbooks: ["Kết nối tri thức"],
      examFocus: "Phần chung + Phân nhánh",
    },
  ],
};

export const EXAM_ROADMAP_STAGES: RoadmapStageItem[] = [
  {
    stageNumber: "1.",
    title: "1. Học bài giảng qua video tương tác",
    description:
      "Mỗi bài giảng gắn mốc câu hỏi tại đúng thời điểm trọng tâm để kiểm tra mức độ hiểu bài trước khi học tiếp.",
    outcome: "Nắm chắc khái niệm theo đúng bộ sách giáo khoa đang học.",
    routeHref: "/student/courses",
    routeLabel: "Mở bài giảng video",
    gradeFocus: {
      "10": "Xem bài giảng nền tảng theo từng chương sách KNTT và CTST.",
      "11": "Hệ thống lý thuyết trọng tâm kèm ví dụ giải chậm từng bước.",
      "12": "Ôn chắc kiến thức lõi Giải tích, Vật lý nhiệt, Hữu cơ, Di truyền.",
    },
  },
  {
    stageNumber: "2.",
    title: "2. Luyện tập từng bài theo bốn mức độ",
    description:
      "Lọc chính xác theo môn, chương, bài học và 4 mức độ từ Nhận biết đến Vận dụng cao; kiểm tra đáp án và lời giải ngay sau từng câu.",
    outcome: "Phát hiện lỗ hổng kiến thức ngay lập tức và làm lại câu từng sai.",
    routeHref: "/student/practice",
    routeLabel: "Vào phòng luyện tập",
    gradeFocus: {
      "10": "Ưu tiên mức Nhận biết và Thông hiểu sau mỗi tiết học trên lớp.",
      "11": "Kết hợp Thông hiểu và Vận dụng để rút ngắn thời gian tính toán.",
      "12": "Luyện sâu Vận dụng cao và lọc riêng nhóm câu hay sai để ôn lại.",
    },
  },
  {
    stageNumber: "3.",
    title: "3. Thi thử chuẩn 2025 và đối chiếu bảng điểm",
    description:
      "Làm đề Giữa kỳ, Cuối kỳ hoặc THPT Quốc gia 2025 trong phòng thi có đếm ngược phía máy chủ, giám sát chuyển tab và chấm điểm lũy tiến.",
    outcome: "Xác nhận năng lực thật qua bảng điểm thang 10 và phân tích từng phần.",
    routeHref: "/student/mock-exams",
    routeLabel: "Vào phòng luyện thi",
    gradeFocus: {
      "10": "Thi thử Giữa kỳ và Cuối kỳ Khối 10 chuẩn ma trận mới.",
      "11": "Kiểm tra Học kỳ Khối 11 đủ 3 dạng câu hỏi chuẩn Bộ GD&ĐT.",
      "12": "Thi thử THPT Quốc gia 2025 (QĐ 764) bám sát thời gian thi thật.",
    },
  },
];

export const QD764_STRUCTURE_ROWS: ExamStructureRow[] = [
  {
    part: "Phần I: Trắc nghiệm nhiều lựa chọn",
    format: "4 phương án A, B, C, D",
    scoringRule: "0,25 điểm mỗi câu đúng",
    notes: "Kiểm tra kiến thức nền tảng ở mức Nhận biết và Thông hiểu",
  },
  {
    part: "Phần II: Trắc nghiệm Đúng hoặc Sai",
    format: "Mỗi câu gồm 4 ý a, b, c, d",
    scoringRule: "Lũy tiến 0,10 / 0,25 / 0,50 / 1,00 điểm",
    notes: "Đúng 1 ý được 0,10; 2 ý được 0,25; 3 ý được 0,50; đủ 4 ý trọn 1,00 điểm",
  },
  {
    part: "Phần III: Trả lời ngắn",
    format: "Nhập giá trị số hoặc kết quả ngắn",
    scoringRule: "0,25 đến 0,50 điểm tùy môn",
    notes: "Chấp nhận dấu phẩy hoặc dấu chấm thập phân theo quy ước bài thi",
  },
];
