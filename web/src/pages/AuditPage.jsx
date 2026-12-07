import LogTable from '../components/LogTable';

export default function AuditPage() {
  return (
    <LogTable
      endpoint="/api/audit/"
      showCategory
      exportKind="audit"
      emptyLabel="No audit entries match this filter."
    />
  );
}
