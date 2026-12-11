import LogTable from '../components/LogTable';

export default function AuditPage() {
  // No category filter: the audit log already shows every category, and the
  // second dropdown crowded the bar. The category pill stays on each row.
  return (
    <LogTable
      endpoint="/api/audit/"
      exportKind="audit"
      emptyLabel="No audit entries match this filter."
    />
  );
}
