import LogTable from '../components/LogTable';
import { useAuth } from '../auth/AuthContext';

export default function AuditPage() {
  const { user } = useAuth();
  return (
    <LogTable
      endpoint="/api/audit/"
      showCategory
      restricted={user?.role === 'coordinator'}
      emptyLabel="No audit entries match this filter."
    />
  );
}
