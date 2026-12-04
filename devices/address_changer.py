import serial
import serial.tools.list_ports
import time
from PySide6.QtCore import QObject, Signal

from devices.commands import COMMAND_SER_NUM, COMMAND_CHANGE_ADDRESS
from devices.device_manager import DeviceManager


class AddressChanger(QObject):
    found = Signal(str, str, int)
    status = Signal(str)
    error = Signal(str)
    
    # def __init__(self):
    #     super().__init__()
    #     self.device_manager = DeviceManager()

    def __init__(self, db_manager, translate):
        super().__init__()
        self.tr = translate
        self.device_manager = DeviceManager(db_manager, translate)
    
    def find_new_device(self, addresses=[200, 201], timeout=0.5):
        available_ports = self._get_available_ports()
        
        for port_name in available_ports:
            for addr in addresses:
                try:
                    with serial.Serial(port_name, baudrate=19200, timeout=timeout) as ser:
                        # packet = bytearray(COMMAND_SER_NUM.data)
                        # packet[3] = addr
                        # crc = self.device_manager.calc_crc(packet)
                        # packet.append(crc)
                        
                        # ser.write(packet)
                        # time.sleep(timeout)
                        
                        #response = ser.read(COMMAND_SER_NUM.length)
                        response = self.device_manager.try_request(
                            ser=ser,
                            package=COMMAND_SER_NUM.data,
                            addr=addr,
                            pause=timeout,
                            expected_length=COMMAND_SER_NUM.length,
                        )

                        # crc_ok = (
                        #     #len(response) == COMMAND_SER_NUM.length
                        #     #self.device_manager.verify_crc(bytearray(response))
                        # )
                        # print(
                        #     f"port={port_name}, address={addr}, "
                        #     f"bytes={len(response)}, response={response.hex(' ')}, crc_ok={crc_ok}"
                        # )
                        # if len(response) != COMMAND_SER_NUM.length:
                        #     continue
                        if response is None:
                            continue
                        
                        # if not self.device_manager.verify_crc(bytearray(response)):
                        #     continue
                        
                        serial_number = self._extract_serial_number(response)
                        
                        if serial_number:
                            self.found.emit(port_name, serial_number, addr)
                            #self.status.emit(f"{self.tr("ac_found")} SN {serial_number}")
                            self.status.emit(self.tr("ac_found").format(sn=serial_number))
                            return (port_name, serial_number, addr)
                            
                except serial.SerialException as e:
                    print(f"port={port_name}, serial error={e}")
                    #self.error.emit(f"{self.tr("ac_port_error")} {port_name}: {e}")
                    self.error.emit(self.tr("ac_port_error").format(port=port_name, error=e))
                    continue
        
        self.status.emit(self.tr("ac_not_found"))
        return (None, None, None)
    
   
    def change_address(self, port, old_address, new_address, expected_sn, timeout=1.0, retries=3):
        expected_sn = str(expected_sn).strip()

        def read_serial_number(ser, address):
            response = self.device_manager.try_request(
                ser=ser,
                package=COMMAND_SER_NUM.data,
                addr=address,
                pause=timeout,
                expected_length=COMMAND_SER_NUM.length,
            )
            if response is None:
                return None
            return self._extract_serial_number(response)

        try:
            with serial.Serial(port, baudrate=19200, timeout=timeout) as ser:
                # The command may have succeeded previously even if its ACK was rejected.
                target_sn = read_serial_number(ser, new_address)
                if target_sn == expected_sn:
                    self.status.emit(
                        #f"Verified SN {expected_sn} already at address {new_address}"
                        self.tr("ac_already_at").format(sn=expected_sn, address=new_address)
                    )
                    return True

                if target_sn is not None:
                    self.status.emit(
                        #f"Address {new_address} belongs to unexpected SN {target_sn}"
                        self.tr("ac_address_busy").format(address=new_address, sn=target_sn)
                    )
                    return False

                current_sn = read_serial_number(ser, old_address)
                if current_sn != expected_sn:
                    self.status.emit(
                        # f"Expected SN {expected_sn} at address {old_address}; "
                        # f"received {current_sn}"
                        self.tr("ac_unexpected_sn").format(address=old_address, expected=expected_sn, received=current_sn)
                    )
                    return False

                cmd = bytearray(COMMAND_CHANGE_ADDRESS.data)
                cmd[3] = old_address
                cmd[5] = new_address
                cmd.append(self.device_manager.calc_crc(cmd))

                ser.reset_input_buffer()
                written = ser.write(cmd)
                if written != len(cmd):
                    self.status.emit(
                        #f"Incomplete command write: {written}/{len(cmd)} bytes"
                        self.tr("ac_write_incomplete").format(written=written, total=len(cmd))
                    )
                    return False

                self.status.emit(
                    # f"Sent address-change command {old_address} -> {new_address}; "
                    # "verifying new address"
                    self.tr("ac_command_sent").format(old=old_address, new=new_address)
                )

                # Do not resend the change command: it may have succeeded without
                # a readable acknowledgment. Retry only the harmless serial query.
                for attempt in range(1, max(1, retries) + 1):
                    time.sleep(timeout)
                    found_sn = read_serial_number(ser, new_address)

                    if found_sn == expected_sn:
                        self.status.emit(
                            #f"Verified SN {expected_sn} at address {new_address}"
                            self.tr("ac_verified").format(sn=expected_sn, address=new_address)
                        )
                        return True

                    self.status.emit(
                        # f"Verification {attempt}/{retries}: "
                        # f"address {new_address} returned {found_sn}"
                        self.tr("ac_verify_attempt").format(attempt=attempt, total=retries, address=new_address, sn=found_sn)
                    )

        except serial.SerialException as error:
            self.status.emit(
                #f"Serial port error on {port}: {error}"
                self.tr("ac_serial_error").format(port=port, error=error)
                )
        except Exception as error:
            self.status.emit(
                #f"Unexpected address-change error: {error}"
                self.tr("ac_unexpected_error").format(error=error)
                )

        return False
    
    def _get_available_ports(self):
        ports = serial.tools.list_ports.comports()
        available = []
        for port in ports:
            is_ftdi = False
            if port.vid is not None and port.vid == 0x0403:
                is_ftdi = True
            if not is_ftdi and port.manufacturer and "FTDI" in port.manufacturer:
                is_ftdi = True
            if is_ftdi:
                available.append(port.device)
        return available
    
    def _extract_serial_number(self, data: bytearray) -> str:
        if len(data) < 9:
            return ""
        s = chr((data[8] & 0x0F) + ord('0'))
        for i in range(7, 4, -1):
            high_self = (data[i] >> 4) & 0x0F
            low_self = data[i] & 0x0F
            s += chr(high_self + ord('0')) + chr(low_self + ord('0'))
        return s