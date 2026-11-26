import { DownloadOutlined, InboxOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, Drawer, Form, Input, List, Modal, Popconfirm, Select, Space, Table, Tabs, Typography, Upload, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useState } from "react";
import { ApiError, api } from "../api";
import type { ImportResult, Page, SchoolClass, Student, StudentDetail, TeacherBrief, User } from "../types";
import { errMsg } from "../utils";

const SIZE = 10;

// ---------------- Lớp học ----------------
interface ClassForm {
  name: string;
  school_year: string;
  homeroom_teacher_id?: number;
}

function ClassesTab() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<SchoolClass | "new" | null>(null);
  const [form] = Form.useForm<ClassForm>();
  const classes = useQuery({ queryKey: ["classes"], queryFn: () => api.get<SchoolClass[]>("/classes") });
  const teachers = useQuery({ queryKey: ["teachers"], queryFn: () => api.get<TeacherBrief[]>("/teachers") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["classes"] });
  const teacherName = (id: number | null) => teachers.data?.find((t) => t.id === id)?.full_name ?? "—";

  const save = useMutation({
    mutationFn: (v: ClassForm) => {
      const body = { name: v.name.trim(), school_year: v.school_year.trim(), homeroom_teacher_id: v.homeroom_teacher_id ?? null };
      return editing && editing !== "new" ? api.patch<SchoolClass>(`/classes/${editing.id}`, body) : api.post<SchoolClass>("/classes", body);
    },
    onSuccess: () => {
      message.success("Đã lưu lớp");
      setEditing(null);
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/classes/${id}`),
    onSuccess: refresh,
    onError: (e) => message.error(errMsg(e)),
  });

  const columns: ColumnsType<SchoolClass> = [
    { title: "Lớp", dataIndex: "name" },
    { title: "Năm học", dataIndex: "school_year" },
    { title: "GV chủ nhiệm", dataIndex: "homeroom_teacher_id", render: (id: number | null) => teacherName(id) },
    {
      title: "Thao tác",
      render: (_v, c) => (
        <Space size="small">
          <Button size="small" onClick={() => setEditing(c)}>
            Sửa
          </Button>
          <Popconfirm title="Xoá lớp này? Học sinh của lớp sẽ chuyển về 'chưa có lớp'." onConfirm={() => del.mutate(c.id)}>
            <Button size="small" danger>
              Xoá
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <>
      <Button type="primary" icon={<PlusOutlined />} style={{ marginBottom: 12 }} onClick={() => setEditing("new")}>
        Thêm lớp
      </Button>
      <Table<SchoolClass> rowKey="id" columns={columns} dataSource={classes.data} loading={classes.isLoading} pagination={false} scroll={{ x: 560 }} />
      <Modal
        title={editing === "new" ? "Thêm lớp" : "Sửa lớp"}
        open={editing !== null}
        okText="Lưu"
        cancelText="Đóng"
        okButtonProps={{ loading: save.isPending }}
        onCancel={() => setEditing(null)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form<ClassForm>
          key={editing === "new" || editing === null ? "new" : editing.id}
          form={form}
          layout="vertical"
          preserve={false}
          initialValues={editing && editing !== "new" ? { name: editing.name, school_year: editing.school_year, homeroom_teacher_id: editing.homeroom_teacher_id ?? undefined } : { school_year: "2025-2026" }}
          onFinish={(v) => save.mutate(v)}
        >
          <Form.Item name="name" label="Tên lớp" rules={[{ required: true, message: "Nhập tên lớp" }]}>
            <Input maxLength={50} placeholder="Ví dụ: 6A1" />
          </Form.Item>
          <Form.Item name="school_year" label="Năm học" rules={[{ required: true }, { pattern: /^\d{4}-\d{4}$/, message: "Dạng 2025-2026" }]}>
            <Input placeholder="2025-2026" />
          </Form.Item>
          <Form.Item name="homeroom_teacher_id" label="Giáo viên chủ nhiệm">
            <Select allowClear showSearch optionFilterProp="label" options={teachers.data?.map((t) => ({ value: t.id, label: t.full_name }))} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}

// ---------------- Học sinh ----------------
interface StudentForm {
  student_code: string;
  full_name: string;
  class_id?: number;
}

function ParentsDrawer({ studentId, onClose }: { studentId: number | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [parentId, setParentId] = useState<number | undefined>();
  const [relation, setRelation] = useState("");
  const detail = useQuery({ queryKey: ["student", studentId], queryFn: () => api.get<StudentDetail>(`/students/${studentId}`), enabled: studentId !== null });
  const parents = useQuery({ queryKey: ["parents-all"], queryFn: () => api.get<Page<User>>("/users?role=parent&limit=200"), enabled: studentId !== null });
  const refresh = () => qc.invalidateQueries({ queryKey: ["student", studentId] });

  const link = useMutation({
    mutationFn: () => api.post<StudentDetail>(`/students/${studentId}/parents`, { parent_id: parentId, relationship: relation.trim() || null }),
    onSuccess: () => {
      message.success("Đã liên kết phụ huynh");
      setParentId(undefined);
      setRelation("");
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const unlink = useMutation({
    mutationFn: (pid: number) => api.del(`/students/${studentId}/parents/${pid}`),
    onSuccess: refresh,
    onError: (e) => message.error(errMsg(e)),
  });

  const linked = new Set(detail.data?.parents.map((p) => p.parent_id));
  return (
    <Drawer title={`Phụ huynh của ${detail.data?.full_name ?? ""}`} open={studentId !== null} onClose={onClose} width={480} destroyOnClose>
      <List
        bordered
        loading={detail.isLoading}
        locale={{ emptyText: "Chưa liên kết phụ huynh nào" }}
        dataSource={detail.data?.parents ?? []}
        renderItem={(p) => (
          <List.Item
            actions={[
              <Popconfirm key="u" title="Gỡ liên kết?" onConfirm={() => unlink.mutate(p.parent_id)}>
                <Button size="small" danger>
                  Gỡ
                </Button>
              </Popconfirm>,
            ]}
          >
            <List.Item.Meta title={`${p.full_name}${p.relationship ? ` (${p.relationship})` : ""}`} description={p.email} />
          </List.Item>
        )}
      />
      <Typography.Title level={5} style={{ marginTop: 24 }}>
        Liên kết thêm phụ huynh
      </Typography.Title>
      <Space direction="vertical" style={{ width: "100%" }}>
        <Select
          showSearch
          optionFilterProp="label"
          placeholder="Chọn phụ huynh"
          style={{ width: "100%" }}
          value={parentId}
          onChange={setParentId}
          options={parents.data?.items.filter((p) => !linked.has(p.id)).map((p) => ({ value: p.id, label: `${p.full_name} – ${p.email}` }))}
        />
        <Input placeholder="Quan hệ (Bố, Mẹ, Ông, Bà...)" value={relation} onChange={(e) => setRelation(e.target.value)} maxLength={30} />
        <Button type="primary" disabled={parentId === undefined} loading={link.isPending} onClick={() => link.mutate()}>
          Liên kết
        </Button>
      </Space>
    </Drawer>
  );
}

function StudentsTab() {
  const qc = useQueryClient();
  const [classId, setClassId] = useState<number | undefined>();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Student | "new" | null>(null);
  const [parentsFor, setParentsFor] = useState<number | null>(null);
  const [form] = Form.useForm<StudentForm>();

  const classes = useQuery({ queryKey: ["classes"], queryFn: () => api.get<SchoolClass[]>("/classes") });
  const params = new URLSearchParams({ skip: String((page - 1) * SIZE), limit: String(SIZE) });
  if (classId !== undefined) params.set("class_id", String(classId));
  if (search.trim()) params.set("q", search.trim());
  const students = useQuery({ queryKey: ["students", classId, search, page], queryFn: () => api.get<Page<Student>>(`/students?${params.toString()}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["students"] });
  const className = (id: number | null) => {
    const c = classes.data?.find((x) => x.id === id);
    return c ? `${c.name} (${c.school_year})` : "Chưa có lớp";
  };

  const save = useMutation({
    mutationFn: (v: StudentForm) => {
      const body = { student_code: v.student_code.trim(), full_name: v.full_name.trim(), class_id: v.class_id ?? null };
      return editing && editing !== "new" ? api.patch<Student>(`/students/${editing.id}`, body) : api.post<Student>("/students", body);
    },
    onSuccess: () => {
      message.success("Đã lưu học sinh");
      setEditing(null);
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/students/${id}`),
    onSuccess: refresh,
    onError: (e) => message.error(errMsg(e)),
  });

  const columns: ColumnsType<Student> = [
    { title: "Mã HS", dataIndex: "student_code" },
    { title: "Họ tên", dataIndex: "full_name" },
    { title: "Lớp", dataIndex: "class_id", render: (id: number | null) => className(id) },
    {
      title: "Thao tác",
      render: (_v, s) => (
        <Space size="small" wrap>
          <Button size="small" onClick={() => setParentsFor(s.id)}>
            Phụ huynh
          </Button>
          <Button size="small" onClick={() => setEditing(s)}>
            Sửa
          </Button>
          <Popconfirm title="Xoá học sinh này?" onConfirm={() => del.mutate(s.id)}>
            <Button size="small" danger>
              Xoá
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const classOptions = classes.data?.map((c) => ({ value: c.id, label: `${c.name} (${c.school_year})` }));

  return (
    <>
      <Space wrap style={{ marginBottom: 12 }}>
        <Select allowClear showSearch optionFilterProp="label" placeholder="Mọi lớp" style={{ width: 200 }} options={classOptions} value={classId} onChange={(v) => { setClassId(v); setPage(1); }} />
        <Input.Search allowClear placeholder="Tìm theo tên hoặc mã" style={{ width: 240 }} onSearch={(v) => { setSearch(v); setPage(1); }} />
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setEditing("new")}>
          Thêm học sinh
        </Button>
      </Space>
      <Table<Student>
        rowKey="id"
        columns={columns}
        dataSource={students.data?.items}
        loading={students.isLoading}
        scroll={{ x: 620 }}
        pagination={{ current: page, pageSize: SIZE, total: students.data?.total, onChange: setPage, showSizeChanger: false }}
      />
      <Modal
        title={editing === "new" ? "Thêm học sinh" : "Sửa học sinh"}
        open={editing !== null}
        okText="Lưu"
        cancelText="Đóng"
        okButtonProps={{ loading: save.isPending }}
        onCancel={() => setEditing(null)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form<StudentForm>
          key={editing === "new" || editing === null ? "new" : editing.id}
          form={form}
          layout="vertical"
          preserve={false}
          initialValues={editing && editing !== "new" ? { student_code: editing.student_code, full_name: editing.full_name, class_id: editing.class_id ?? undefined } : undefined}
          onFinish={(v) => save.mutate(v)}
        >
          <Form.Item name="student_code" label="Mã học sinh" rules={[{ required: true, message: "Nhập mã học sinh" }]}>
            <Input maxLength={30} />
          </Form.Item>
          <Form.Item name="full_name" label="Họ tên" rules={[{ required: true, message: "Nhập họ tên" }]}>
            <Input maxLength={150} />
          </Form.Item>
          <Form.Item name="class_id" label="Lớp">
            <Select allowClear showSearch optionFilterProp="label" options={classOptions} />
          </Form.Item>
        </Form>
      </Modal>
      <ParentsDrawer studentId={parentsFor} onClose={() => setParentsFor(null)} />
    </>
  );
}

// ---------------- Import Excel ----------------
function ImportTab() {
  const qc = useQueryClient();
  const [result, setResult] = useState<ImportResult | null>(null);
  const [errors, setErrors] = useState<{ row: number; message: string }[]>([]);

  const run = useMutation({
    mutationFn: (file: File) => api.upload<ImportResult>("/import/students", file),
    onSuccess: (r) => {
      setResult(r);
      setErrors([]);
      qc.invalidateQueries();
      message.success("Import thành công");
    },
    onError: (e) => {
      setResult(null);
      const detail = e instanceof ApiError ? (e.detail as { errors?: { row: number; message: string }[] } | undefined) : undefined;
      if (detail && Array.isArray(detail.errors)) setErrors(detail.errors);
      else {
        setErrors([]);
        message.error(errMsg(e));
      }
    },
  });

  const downloadCsv = () => {
    if (!result) return;
    const rows = result.accounts.map((a) => `"${a.full_name.replace(/"/g, '""')}",${a.email},${a.password}`);
    const csv = "\ufeff" + ["Họ tên,Email,Mật khẩu", ...rows].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "tai_khoan_phu_huynh.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="Mỗi dòng của file là một cặp (học sinh – phụ huynh). Học sinh có 2 phụ huynh thì ghi 2 dòng. Nếu một dòng có lỗi, toàn bộ file sẽ không được nhập."
      />
      <Button icon={<DownloadOutlined />} onClick={() => api.download("/import/template", "mau_import_hoc_sinh.xlsx").catch((e) => message.error(errMsg(e)))}>
        Tải file Excel mẫu
      </Button>
      <Upload.Dragger
        accept=".xlsx"
        multiple={false}
        showUploadList={false}
        disabled={run.isPending}
        customRequest={({ file, onSuccess, onError }) => {
          run.mutate(file as File, {
            onSuccess: () => onSuccess?.("ok"),
            onError: (e) => onError?.(e as Error),
          });
        }}
      >
        <p className="ant-upload-drag-icon">
          <InboxOutlined />
        </p>
        <p className="ant-upload-text">Bấm hoặc kéo file .xlsx vào đây để nhập</p>
      </Upload.Dragger>

      {errors.length > 0 && (
        <Alert
          type="error"
          showIcon
          message="File có lỗi, chưa nhập dòng nào"
          description={
            <ul style={{ paddingLeft: 18, margin: 0 }}>
              {errors.map((e, i) => (
                <li key={i}>
                  {e.row > 0 ? `Dòng ${e.row}: ` : ""}
                  {e.message}
                </li>
              ))}
            </ul>
          }
        />
      )}

      {result && (
        <Card title="Kết quả nhập">
          <Descriptions size="small" column={2}>
            <Descriptions.Item label="Lớp mới">{result.classes_created}</Descriptions.Item>
            <Descriptions.Item label="Học sinh mới">{result.students_created}</Descriptions.Item>
            <Descriptions.Item label="Phụ huynh mới">{result.parents_created}</Descriptions.Item>
            <Descriptions.Item label="Liên kết mới">{result.links_created}</Descriptions.Item>
          </Descriptions>
          {result.accounts.length > 0 && (
            <>
              <Alert
                type="warning"
                showIcon
                style={{ margin: "12px 0" }}
                message="Hãy lưu danh sách mật khẩu này ngay. Mật khẩu chỉ hiển thị một lần và không xem lại được sau khi rời trang."
              />
              <Button icon={<DownloadOutlined />} onClick={downloadCsv} style={{ marginBottom: 12 }}>
                Tải danh sách tài khoản (CSV)
              </Button>
              <Table
                size="small"
                rowKey="email"
                pagination={false}
                dataSource={result.accounts}
                scroll={{ x: 480 }}
                columns={[
                  { title: "Họ tên", dataIndex: "full_name" },
                  { title: "Email", dataIndex: "email" },
                  { title: "Mật khẩu", dataIndex: "password", render: (v: string) => <Typography.Text code copyable>{v}</Typography.Text> },
                ]}
              />
            </>
          )}
        </Card>
      )}
    </Space>
  );
}

export default function SchoolPage() {
  return (
    <Card title="Lớp học và học sinh">
      <Tabs
        items={[
          { key: "classes", label: "Lớp học", children: <ClassesTab /> },
          { key: "students", label: "Học sinh", children: <StudentsTab /> },
          { key: "import", label: "Nhập từ Excel", children: <ImportTab /> },
        ]}
      />
    </Card>
  );
}
