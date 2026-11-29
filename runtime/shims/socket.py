"This module provides socket operations and some related functions.\nOn Unix, it supports IP (Internet Protocol) and Unix domain sockets.\nOn other systems, it only supports IP. Functions specific for a\nsocket are available as methods of the socket object.\n\nFunctions:\n\nsocket() -- create a new socket object\nsocketpair() -- create a pair of new socket objects [*]\nfromfd() -- create a socket object from an open file descriptor [*]\nsend_fds() -- Send file descriptor to the socket.\nrecv_fds() -- Receive file descriptors from the socket.\nfromshare() -- create a socket object from data received from socket.share() [*]\ngethostname() -- return the current hostname\ngethostbyname() -- map a hostname to its IP number\ngethostbyaddr() -- map an IP number or hostname to DNS info\ngetservbyname() -- map a service name and a protocol name to a port number\ngetprotobyname() -- map a protocol name (e.g. 'tcp') to a number\nntohs(), ntohl() -- convert 16, 32 bit int from network to host byte order\nhtons(), htonl() -- convert 16, 32 bit int from host to network byte order\ninet_aton() -- convert IP addr string (123.45.67.89) to 32-bit packed format\ninet_ntoa() -- convert 32-bit packed format IP to string (123.45.67.89)\nsocket.getdefaulttimeout() -- get the default timeout value\nsocket.setdefaulttimeout() -- set the default timeout value\ncreate_connection() -- connects to an address, with an optional timeout and\n                       optional source address.\ncreate_server() -- create a TCP socket and bind it to a specified address.\n\n [*] not available on all platforms!\n\nSpecial objects:\n\nSocketType -- type object for socket objects\nerror -- exception raised for I/O errors\nhas_ipv6 -- boolean value indicating if IPv6 is supported\n\nIntEnum constants:\n\nAF_INET, AF_UNIX -- socket domains (first argument to socket() call)\nSOCK_STREAM, SOCK_DGRAM, SOCK_RAW -- socket types (second argument)\n\nInteger constants:\n\nMany other constants may be defined; these may be used in calls to\nthe setsockopt() and getsockopt() methods.\n"
# Bella phase-1 shim (manifest.toml [phase1.shim]; spec section 7, the Network row: [P2+]), written by tools/shim_names.py from
# CPython 3.15.2: do not edit. The import succeeds, for what in the closure imports it (uuid's _arp_getnode, inside the function).
# A name CPython's module has stops the program when it is read, with the milestone, which no except clause catches, and so
# does dir(); any other name is an AttributeError, as CPython's module answers it. `_bella` is provided by the runtime:
# refuse(message) stops the program.

_bella_names = frozenset({
    'AF_ALG', 'AF_APPLETALK', 'AF_ASH', 'AF_ATMPVC', 'AF_ATMSVC', 'AF_AX25', 'AF_BRIDGE', 'AF_CAN', 'AF_DECnet',
    'AF_ECONET', 'AF_INET', 'AF_INET6', 'AF_IPX', 'AF_IRDA', 'AF_KEY', 'AF_LLC', 'AF_NETBEUI', 'AF_NETLINK',
    'AF_NETROM', 'AF_PACKET', 'AF_PPPOX', 'AF_RDS', 'AF_ROSE', 'AF_ROUTE', 'AF_SECURITY', 'AF_SNA', 'AF_TIPC',
    'AF_UNIX', 'AF_UNSPEC', 'AF_VSOCK', 'AF_WANPIPE', 'AF_X25', 'AI_ADDRCONFIG', 'AI_ALL', 'AI_CANONNAME',
    'AI_NUMERICHOST', 'AI_NUMERICSERV', 'AI_PASSIVE', 'AI_V4MAPPED', 'ALG_OP_DECRYPT', 'ALG_OP_ENCRYPT', 'ALG_OP_SIGN',
    'ALG_OP_VERIFY', 'ALG_SET_AEAD_ASSOCLEN', 'ALG_SET_AEAD_AUTHSIZE', 'ALG_SET_IV', 'ALG_SET_KEY', 'ALG_SET_OP',
    'ALG_SET_PUBKEY', 'AddressFamily', 'AddressInfo', 'CAN_BCM', 'CAN_BCM_CAN_FD_FRAME', 'CAN_BCM_RX_ANNOUNCE_RESUME',
    'CAN_BCM_RX_CHANGED', 'CAN_BCM_RX_CHECK_DLC', 'CAN_BCM_RX_DELETE', 'CAN_BCM_RX_FILTER_ID',
    'CAN_BCM_RX_NO_AUTOTIMER', 'CAN_BCM_RX_READ', 'CAN_BCM_RX_RTR_FRAME', 'CAN_BCM_RX_SETUP', 'CAN_BCM_RX_STATUS',
    'CAN_BCM_RX_TIMEOUT', 'CAN_BCM_SETTIMER', 'CAN_BCM_STARTTIMER', 'CAN_BCM_TX_ANNOUNCE', 'CAN_BCM_TX_COUNTEVT',
    'CAN_BCM_TX_CP_CAN_ID', 'CAN_BCM_TX_DELETE', 'CAN_BCM_TX_EXPIRED', 'CAN_BCM_TX_READ', 'CAN_BCM_TX_RESET_MULTI_IDX',
    'CAN_BCM_TX_SEND', 'CAN_BCM_TX_SETUP', 'CAN_BCM_TX_STATUS', 'CAN_EFF_FLAG', 'CAN_EFF_MASK', 'CAN_ERR_FLAG',
    'CAN_ERR_MASK', 'CAN_ISOTP', 'CAN_ISOTP_CHK_PAD_DATA', 'CAN_ISOTP_CHK_PAD_LEN', 'CAN_ISOTP_DEFAULT_EXT_ADDRESS',
    'CAN_ISOTP_DEFAULT_FLAGS', 'CAN_ISOTP_DEFAULT_FRAME_TXTIME', 'CAN_ISOTP_DEFAULT_LL_MTU',
    'CAN_ISOTP_DEFAULT_LL_TX_DL', 'CAN_ISOTP_DEFAULT_LL_TX_FLAGS', 'CAN_ISOTP_DEFAULT_PAD_CONTENT',
    'CAN_ISOTP_DEFAULT_RECV_BS', 'CAN_ISOTP_DEFAULT_RECV_STMIN', 'CAN_ISOTP_DEFAULT_RECV_WFTMAX',
    'CAN_ISOTP_EXTEND_ADDR', 'CAN_ISOTP_FORCE_RXSTMIN', 'CAN_ISOTP_FORCE_TXSTMIN', 'CAN_ISOTP_HALF_DUPLEX',
    'CAN_ISOTP_LISTEN_MODE', 'CAN_ISOTP_LL_OPTS', 'CAN_ISOTP_OPTS', 'CAN_ISOTP_RECV_FC', 'CAN_ISOTP_RX_EXT_ADDR',
    'CAN_ISOTP_RX_PADDING', 'CAN_ISOTP_RX_STMIN', 'CAN_ISOTP_SF_BROADCAST', 'CAN_ISOTP_TX_PADDING',
    'CAN_ISOTP_TX_STMIN', 'CAN_ISOTP_WAIT_TX_DONE', 'CAN_J1939', 'CAN_RAW', 'CAN_RAW_ERR_FILTER', 'CAN_RAW_FD_FRAMES',
    'CAN_RAW_FILTER', 'CAN_RAW_JOIN_FILTERS', 'CAN_RAW_LOOPBACK', 'CAN_RAW_RECV_OWN_MSGS', 'CAN_RTR_FLAG',
    'CAN_SFF_MASK', 'CAPI', 'CMSG_LEN', 'CMSG_SPACE', 'EAGAIN', 'EAI_ADDRFAMILY', 'EAI_AGAIN', 'EAI_BADFLAGS',
    'EAI_FAIL', 'EAI_FAMILY', 'EAI_MEMORY', 'EAI_NODATA', 'EAI_NONAME', 'EAI_OVERFLOW', 'EAI_SERVICE', 'EAI_SOCKTYPE',
    'EAI_SYSTEM', 'EBADF', 'ETHERTYPE_ARP', 'ETHERTYPE_IP', 'ETHERTYPE_IPV6', 'ETHERTYPE_VLAN', 'ETH_P_ALL',
    'EWOULDBLOCK', 'INADDR_ALLHOSTS_GROUP', 'INADDR_ANY', 'INADDR_BROADCAST', 'INADDR_LOOPBACK',
    'INADDR_MAX_LOCAL_GROUP', 'INADDR_NONE', 'INADDR_UNSPEC_GROUP', 'IOCTL_VM_SOCKETS_GET_LOCAL_CID',
    'IPPORT_RESERVED', 'IPPORT_USERRESERVED', 'IPPROTO_AH', 'IPPROTO_DSTOPTS', 'IPPROTO_EGP', 'IPPROTO_ESP',
    'IPPROTO_FRAGMENT', 'IPPROTO_GRE', 'IPPROTO_HOPOPTS', 'IPPROTO_ICMP', 'IPPROTO_ICMPV6', 'IPPROTO_IDP',
    'IPPROTO_IGMP', 'IPPROTO_IP', 'IPPROTO_IPIP', 'IPPROTO_IPV6', 'IPPROTO_NONE', 'IPPROTO_PIM', 'IPPROTO_PUP',
    'IPPROTO_RAW', 'IPPROTO_ROUTING', 'IPPROTO_RSVP', 'IPPROTO_SCTP', 'IPPROTO_TCP', 'IPPROTO_TP', 'IPPROTO_UDP',
    'IPPROTO_UDPLITE', 'IPV6_CHECKSUM', 'IPV6_DONTFRAG', 'IPV6_DSTOPTS', 'IPV6_HDRINCL', 'IPV6_HOPLIMIT',
    'IPV6_HOPOPTS', 'IPV6_JOIN_GROUP', 'IPV6_LEAVE_GROUP', 'IPV6_MULTICAST_HOPS', 'IPV6_MULTICAST_IF',
    'IPV6_MULTICAST_LOOP', 'IPV6_NEXTHOP', 'IPV6_PATHMTU', 'IPV6_PKTINFO', 'IPV6_RECVDSTOPTS', 'IPV6_RECVERR',
    'IPV6_RECVHOPLIMIT', 'IPV6_RECVHOPOPTS', 'IPV6_RECVPATHMTU', 'IPV6_RECVPKTINFO', 'IPV6_RECVRTHDR',
    'IPV6_RECVTCLASS', 'IPV6_RTHDR', 'IPV6_RTHDRDSTOPTS', 'IPV6_RTHDR_TYPE_0', 'IPV6_TCLASS', 'IPV6_UNICAST_HOPS',
    'IPV6_V6ONLY', 'IP_ADD_MEMBERSHIP', 'IP_ADD_SOURCE_MEMBERSHIP', 'IP_BIND_ADDRESS_NO_PORT', 'IP_BLOCK_SOURCE',
    'IP_DEFAULT_MULTICAST_LOOP', 'IP_DEFAULT_MULTICAST_TTL', 'IP_DROP_MEMBERSHIP', 'IP_DROP_SOURCE_MEMBERSHIP',
    'IP_FREEBIND', 'IP_HDRINCL', 'IP_MAX_MEMBERSHIPS', 'IP_MULTICAST_IF', 'IP_MULTICAST_LOOP', 'IP_MULTICAST_TTL',
    'IP_OPTIONS', 'IP_PKTINFO', 'IP_RECVERR', 'IP_RECVOPTS', 'IP_RECVORIGDSTADDR', 'IP_RECVRETOPTS', 'IP_RECVTOS',
    'IP_RECVTTL', 'IP_RETOPTS', 'IP_TOS', 'IP_TRANSPARENT', 'IP_TTL', 'IP_UNBLOCK_SOURCE', 'IntEnum', 'IntFlag',
    'J1939_EE_INFO_NONE', 'J1939_EE_INFO_TX_ABORT', 'J1939_FILTER_MAX', 'J1939_IDLE_ADDR', 'J1939_MAX_UNICAST_ADDR',
    'J1939_NLA_BYTES_ACKED', 'J1939_NLA_PAD', 'J1939_NO_ADDR', 'J1939_NO_NAME', 'J1939_NO_PGN',
    'J1939_PGN_ADDRESS_CLAIMED', 'J1939_PGN_ADDRESS_COMMANDED', 'J1939_PGN_MAX', 'J1939_PGN_PDU1_MAX',
    'J1939_PGN_REQUEST', 'MSG_CMSG_CLOEXEC', 'MSG_CONFIRM', 'MSG_CTRUNC', 'MSG_DONTROUTE', 'MSG_DONTWAIT', 'MSG_EOR',
    'MSG_ERRQUEUE', 'MSG_FASTOPEN', 'MSG_MORE', 'MSG_NOSIGNAL', 'MSG_OOB', 'MSG_PEEK', 'MSG_TRUNC', 'MSG_WAITALL',
    'MsgFlag', 'NETLINK_CRYPTO', 'NETLINK_DNRTMSG', 'NETLINK_FIREWALL', 'NETLINK_IP6_FW', 'NETLINK_NFLOG',
    'NETLINK_ROUTE', 'NETLINK_USERSOCK', 'NETLINK_XFRM', 'NI_DGRAM', 'NI_IDN', 'NI_MAXHOST', 'NI_MAXSERV',
    'NI_NAMEREQD', 'NI_NOFQDN', 'NI_NUMERICHOST', 'NI_NUMERICSERV', 'PACKET_BROADCAST', 'PACKET_FASTROUTE',
    'PACKET_HOST', 'PACKET_LOOPBACK', 'PACKET_MULTICAST', 'PACKET_OTHERHOST', 'PACKET_OUTGOING', 'PF_CAN', 'PF_PACKET',
    'PF_RDS', 'SCM_CREDENTIALS', 'SCM_J1939_DEST_ADDR', 'SCM_J1939_DEST_NAME', 'SCM_J1939_ERRQUEUE', 'SCM_J1939_PRIO',
    'SCM_RIGHTS', 'SHUT_RD', 'SHUT_RDWR', 'SHUT_WR', 'SOCK_CLOEXEC', 'SOCK_DGRAM', 'SOCK_NONBLOCK', 'SOCK_RAW',
    'SOCK_RDM', 'SOCK_SEQPACKET', 'SOCK_STREAM', 'SOL_ALG', 'SOL_CAN_BASE', 'SOL_CAN_ISOTP', 'SOL_CAN_RAW', 'SOL_IP',
    'SOL_SOCKET', 'SOL_TCP', 'SOL_TIPC', 'SOL_UDP', 'SOMAXCONN', 'SO_ACCEPTCONN', 'SO_BINDTODEVICE',
    'SO_BINDTOIFINDEX', 'SO_BROADCAST', 'SO_DEBUG', 'SO_DOMAIN', 'SO_DONTROUTE', 'SO_ERROR', 'SO_INCOMING_CPU',
    'SO_J1939_ERRQUEUE', 'SO_J1939_FILTER', 'SO_J1939_PROMISC', 'SO_J1939_SEND_PRIO', 'SO_KEEPALIVE', 'SO_LINGER',
    'SO_MARK', 'SO_OOBINLINE', 'SO_ORIGINAL_DST', 'SO_PASSCRED', 'SO_PASSRIGHTS', 'SO_PASSSEC', 'SO_PEERCRED',
    'SO_PEERSEC', 'SO_PRIORITY', 'SO_PROTOCOL', 'SO_RCVBUF', 'SO_RCVLOWAT', 'SO_RCVTIMEO', 'SO_REUSEADDR',
    'SO_REUSEPORT', 'SO_SNDBUF', 'SO_SNDLOWAT', 'SO_SNDTIMEO', 'SO_TYPE', 'SO_VM_SOCKETS_BUFFER_MAX_SIZE',
    'SO_VM_SOCKETS_BUFFER_MIN_SIZE', 'SO_VM_SOCKETS_BUFFER_SIZE', 'SocketIO', 'SocketKind', 'SocketType',
    'TCP_CONGESTION', 'TCP_CORK', 'TCP_DEFER_ACCEPT', 'TCP_FASTOPEN', 'TCP_INFO', 'TCP_KEEPCNT', 'TCP_KEEPIDLE',
    'TCP_KEEPINTVL', 'TCP_LINGER2', 'TCP_MAXSEG', 'TCP_MD5SIG', 'TCP_NODELAY', 'TCP_QUEUE_SEQ', 'TCP_QUICKACK',
    'TCP_REPAIR', 'TCP_REPAIR_OPTIONS', 'TCP_REPAIR_QUEUE', 'TCP_SYNCNT', 'TCP_THIN_DUPACK',
    'TCP_THIN_LINEAR_TIMEOUTS', 'TCP_TIMESTAMP', 'TCP_USER_TIMEOUT', 'TCP_WINDOW_CLAMP', 'TIPC_ADDR_ID',
    'TIPC_ADDR_NAME', 'TIPC_ADDR_NAMESEQ', 'TIPC_CFG_SRV', 'TIPC_CLUSTER_SCOPE', 'TIPC_CONN_TIMEOUT',
    'TIPC_CRITICAL_IMPORTANCE', 'TIPC_DEST_DROPPABLE', 'TIPC_HIGH_IMPORTANCE', 'TIPC_IMPORTANCE',
    'TIPC_LOW_IMPORTANCE', 'TIPC_MEDIUM_IMPORTANCE', 'TIPC_NODE_SCOPE', 'TIPC_PUBLISHED', 'TIPC_SRC_DROPPABLE',
    'TIPC_SUBSCR_TIMEOUT', 'TIPC_SUB_CANCEL', 'TIPC_SUB_PORTS', 'TIPC_SUB_SERVICE', 'TIPC_TOP_SRV',
    'TIPC_WAIT_FOREVER', 'TIPC_WITHDRAWN', 'TIPC_ZONE_SCOPE', 'UDPLITE_RECV_CSCOV', 'UDPLITE_SEND_CSCOV',
    'VMADDR_CID_ANY', 'VMADDR_CID_HOST', 'VMADDR_CID_LOCAL', 'VMADDR_PORT_ANY', 'VM_SOCKETS_INVALID_VERSION',
    '_GLOBAL_DEFAULT_TIMEOUT', '_GiveupOnSendfile', '_LOCALHOST', '_LOCALHOST_V6', '__all__', '_blocking_errnos',
    '_fallback_socketpair', '_intenum_converter', '_socket', 'close', 'create_connection', 'create_server', 'dup',
    'errno', 'error', 'fromfd', 'gaierror', 'getaddrinfo', 'getdefaulttimeout', 'getfqdn', 'gethostbyaddr',
    'gethostbyname', 'gethostbyname_ex', 'gethostname', 'getnameinfo', 'getprotobyname', 'getservbyname',
    'getservbyport', 'has_dualstack_ipv6', 'has_ipv6', 'herror', 'htonl', 'htons', 'if_indextoname', 'if_nameindex',
    'if_nametoindex', 'inet_aton', 'inet_ntoa', 'inet_ntop', 'inet_pton', 'io', 'ntohl', 'ntohs', 'os', 'partial',
    'recv_fds', 'send_fds', 'setdefaulttimeout', 'sethostname', 'socket', 'socketpair', 'sys', 'timeout',
})


def __getattr__(name):
    if name in _bella_names:
        _bella.refuse(f"{__name__}.{name} (sockets: [P2+], spec section 7's Network row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    _bella.refuse(f"dir({__name__}) (sockets: [P2+], spec section 7's Network row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
