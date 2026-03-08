import nationalHousingBankLogo from "./assets/banks/national-housing-bank.png";
import punjabAndSindBankLogo from "./assets/banks/punjab-and-sind-bank.svg";
import sidbiLogo from "./assets/banks/sidbi.png";
import ucoBankLogo from "./assets/banks/uco-bank.png";

const BANK_LOGOS = {
  "national housing bank": nationalHousingBankLogo,
  "small industries development bank of india (sidbi)": sidbiLogo,
  "small industries development bank of india": sidbiLogo,
  sidbi: sidbiLogo,
  "punjab & sind bank": punjabAndSindBankLogo,
  "punjab and sind bank": punjabAndSindBankLogo,
  "uco bank": ucoBankLogo,
};

function normalizeBankName(bankName) {
  return String(bankName || "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

export function getBankLogo(bankName) {
  return BANK_LOGOS[normalizeBankName(bankName)] || null;
}

export function getBankInitials(bankName) {
  const words = String(bankName || "Bank")
    .split(/[\s()&-]+/)
    .map((word) => word.trim())
    .filter(Boolean);
  if (!words.length) {
    return "BK";
  }
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() || "")
    .join("");
}
