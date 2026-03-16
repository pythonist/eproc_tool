import { createTheme } from "@mui/material/styles";

export const appTheme = createTheme({
  palette: {
    mode: "light",
    primary: {
      main: "#D04A02",
      dark: "#A53A00",
      light: "#FFF5EC",
    },
    secondary: {
      main: "#26231F",
      dark: "#181512",
      light: "#F4EFE8",
    },
    success: {
      main: "#2E844A",
    },
    warning: {
      main: "#DD7A01",
    },
    error: {
      main: "#BA0517",
    },
    background: {
      default: "#F6F2EC",
      paper: "#FFFEFC",
    },
    text: {
      primary: "#181818",
      secondary: "#6B7280",
    },
    divider: "#DFD8CF",
  },
  shape: {
    borderRadius: 14,
  },
  typography: {
    fontFamily: '"Manrope", "Segoe UI Variable", "Segoe UI", sans-serif',
    h1: {
      fontFamily: '"Space Grotesk", "Manrope", sans-serif',
      fontWeight: 700,
      letterSpacing: "-0.03em",
    },
    h2: {
      fontFamily: '"Space Grotesk", "Manrope", sans-serif',
      fontWeight: 700,
      letterSpacing: "-0.03em",
    },
    h3: {
      fontFamily: '"Space Grotesk", "Manrope", sans-serif',
      fontWeight: 700,
      letterSpacing: "-0.02em",
    },
    h4: {
      fontFamily: '"Space Grotesk", "Manrope", sans-serif',
      fontWeight: 700,
      letterSpacing: "-0.02em",
    },
    button: {
      textTransform: "none",
      fontWeight: 700,
    },
  },
  components: {
    MuiAppBar: {
      styleOverrides: {
        root: {
          backgroundColor: "rgba(246, 242, 236, 0.88)",
          backgroundImage: "none",
          color: "#181818",
          boxShadow: "none",
          backdropFilter: "blur(16px)",
          borderBottom: "1px solid rgba(45, 45, 45, 0.08)",
        },
      },
    },
    MuiPaper: {
      styleOverrides: {
        root: {
          backgroundImage: "none",
        },
      },
    },
    MuiCard: {
      styleOverrides: {
        root: {
          border: "1px solid rgba(223, 216, 207, 0.92)",
          boxShadow: "0 10px 24px rgba(24, 24, 24, 0.04)",
          backgroundColor: "#FFFEFC",
          backgroundImage: "none",
        },
      },
    },
    MuiButton: {
      defaultProps: {
        disableElevation: true,
      },
      styleOverrides: {
        root: {
          borderRadius: 12,
          paddingInline: 18,
          fontWeight: 700,
          minHeight: 44,
        },
        containedPrimary: {
          backgroundImage: "none",
          backgroundColor: "#D04A02",
          color: "#FFFFFF",
          boxShadow: "0 8px 18px rgba(208, 74, 2, 0.16)",
          "&:hover": {
            backgroundImage: "none",
            backgroundColor: "#B53F02",
            boxShadow: "0 10px 20px rgba(208, 74, 2, 0.18)",
          },
        },
        outlined: {
          backgroundColor: "#FFFFFF",
          color: "#B53F02",
          borderColor: "rgba(208, 74, 2, 0.20)",
          "&:hover": {
            borderColor: "#D04A02",
            backgroundColor: "#FFF8F1",
          },
        },
        text: {
          color: "#B53F02",
        },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: {
          borderRadius: 999,
          fontWeight: 700,
        },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: {
          minHeight: 40,
          borderRadius: 999,
          marginRight: 0,
          minWidth: 0,
        },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          borderRadius: 12,
          backgroundColor: "#FFFFFF",
        },
      },
    },
    MuiTableCell: {
      styleOverrides: {
        head: {
          fontWeight: 800,
          color: "#6B7280",
          backgroundColor: "#F8F5F2",
        },
      },
    },
    MuiDialog: {
      styleOverrides: {
        paper: {
          backgroundColor: "#FFFFFF",
          backgroundImage: "none",
        },
      },
    },
  },
});
