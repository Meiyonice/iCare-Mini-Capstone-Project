import LogTable from '../components/LogTable';

export default function AuditPage() {
  // No category filter: the audit log already shows every category, and a
  // second dropdown crowded the bar. The action filter stays on the bar.
  return (
    <LogTable
      endpoint="/api/audit/"
      exportKind="audit"
      emptyLabel="No audit entries match this filter."
    />
  );
}
