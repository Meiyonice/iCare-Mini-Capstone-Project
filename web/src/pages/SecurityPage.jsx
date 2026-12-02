import LogTable from '../components/LogTable';

export default function SecurityPage() {
  return (
    <LogTable
      endpoint="/api/security/"
      emptyLabel="No security events match this filter. Sign-ins and failed attempts appear here."
    />
  );
}
