import { describe, expect, it } from 'vitest'
import { render, screen } from '@/test/utils'
import UserFriendlyError from './UserFriendlyError'

describe('UserFriendlyError lifecycle', () => {
  it('can show, clear and show an error without changing the hook order', () => {
    const { rerender } = render(<UserFriendlyError error={null} />)
    expect(screen.queryByText('网络连接异常')).not.toBeInTheDocument()
    rerender(<UserFriendlyError error={new Error('network')} category="network" />)
    expect(screen.getByText('网络连接异常')).toBeInTheDocument()
    rerender(<UserFriendlyError error={null} />)
    expect(screen.queryByText('网络连接异常')).not.toBeInTheDocument()
    rerender(<UserFriendlyError error="HTTP 503" category="server_error" />)
    expect(screen.getByText('服务器暂时不可用')).toBeInTheDocument()
  })
})
